"""Literature MCP server: PubMed, Europe PMC, bioRxiv/medRxiv, OpenAlex, Crossref,
and the user's Zotero library. (Semantic Scholar tools are present but off.)

Run over stdio:  .venv/bin/python mcp/literature_server.py
"""
from __future__ import annotations

import os
import re
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mcp.server.mcpserver import MCPServer  # noqa: E402

from _http import fail, get, ncbi_get, not_configured, out  # noqa: E402

server = MCPServer(
    "literature",
    instructions=(
        "Search and read the biomedical literature. Cite only records these "
        "tools returned in this session, by PMID or DOI. A tool error is a "
        "failed lookup, not evidence that nothing exists."
    ),
)

EPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest"
OPENALEX = "https://api.openalex.org"


def _openalex_params(params: dict) -> dict:
    key = os.environ.get("OPENALEX_API_KEY")
    if key:
        params = {**params, "api_key": key}
    return params


def _doi(doi: str) -> str:
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", doi.strip(), flags=re.I)


@server.tool()
def search_pubmed(
    query: str, max_results: int = 10, min_year: int | None = None, sort: str = "relevance"
) -> str:
    """Search PubMed. Supports full PubMed syntax (MeSH, [tiab], AND/OR/NOT).

    sort is "relevance" or "pub_date". Returns PMID, title, journal, year,
    authors, DOI and publication types. Use get_pubmed_abstracts to read them.
    """
    try:
        params = {
            "db": "pubmed",
            "term": query,
            "retmode": "json",
            "retmax": min(max_results, 50),
            "sort": sort,
        }
        if min_year:
            params.update(datetype="pdat", mindate=str(min_year), maxdate="3000")
        found = ncbi_get("esearch.fcgi", params).json()["esearchresult"]
        ids = found.get("idlist", [])
        records = []
        if ids:
            summ = ncbi_get(
                "esummary.fcgi", {"db": "pubmed", "id": ",".join(ids), "retmode": "json"}
            ).json()["result"]
            for pmid in ids:
                r = summ.get(pmid, {})
                doi = next(
                    (a["value"] for a in r.get("articleids", []) if a["idtype"] == "doi"),
                    None,
                )
                records.append(
                    {
                        "pmid": pmid,
                        "title": r.get("title"),
                        "journal": r.get("fulljournalname"),
                        "pubdate": r.get("pubdate"),
                        "authors": [a["name"] for a in r.get("authors", [])[:6]],
                        "doi": doi,
                        "pubtypes": r.get("pubtype"),
                    }
                )
        return out({"total_hits": int(found.get("count", 0)), "records": records})
    except Exception as exc:  # noqa: BLE001
        return fail("PubMed", exc)


@server.tool()
def get_pubmed_abstracts(pmids: list[str]) -> str:
    """Fetch full abstracts, MeSH terms and publication types for up to 20 PMIDs."""
    try:
        xml = ncbi_get(
            "efetch.fcgi", {"db": "pubmed", "id": ",".join(pmids[:20]), "retmode": "xml"}
        ).text
        records = []
        for art in ET.fromstring(xml).iter("PubmedArticle"):
            parts = []
            for a in art.iter("AbstractText"):
                label = a.get("Label")
                text = "".join(a.itertext()).strip()
                parts.append(f"{label}: {text}" if label else text)
            records.append(
                {
                    "pmid": art.findtext(".//PMID"),
                    "title": "".join(art.find(".//ArticleTitle").itertext())
                    if art.find(".//ArticleTitle") is not None
                    else None,
                    "journal": art.findtext(".//Journal/Title"),
                    "year": art.findtext(".//JournalIssue/PubDate/Year")
                    or art.findtext(".//JournalIssue/PubDate/MedlineDate"),
                    "abstract": "\n".join(parts) or None,
                    "mesh": [m.findtext("DescriptorName") for m in art.iter("MeshHeading")],
                    "pubtypes": [p.text for p in art.iter("PublicationType")],
                }
            )
        return out({"records": records})
    except Exception as exc:  # noqa: BLE001
        return fail("PubMed", exc)


@server.tool()
def search_europe_pmc(
    query: str, max_results: int = 10, preprints_only: bool = False, sort_by_citations: bool = False
) -> str:
    """Search Europe PMC: PubMed plus preprints (bioRxiv, medRxiv) and open full text.

    Supports Europe PMC syntax, e.g. TITLE:"...", ABSTRACT:"...", PUB_YEAR:[2023 TO 2026],
    OPEN_ACCESS:y. This is the tool for keyword search over preprints. Returns
    abstracts inline, the source (MED = PubMed, PPR = preprint, PMC), citation
    count, and the PMCID to pass to get_full_text when open access.
    """
    try:
        q = f"({query}) AND SRC:PPR" if preprints_only else query
        params = {
            "query": q,
            "format": "json",
            "resultType": "core",
            "pageSize": min(max_results, 50),
        }
        if sort_by_citations:
            params["sort"] = "CITED desc"
        data = get(f"{EPMC}/search", params).json()
        records = [
            {
                "id": r.get("id"),
                "source": r.get("source"),
                "pmid": r.get("pmid"),
                "pmcid": r.get("pmcid"),
                "doi": r.get("doi"),
                "title": r.get("title"),
                "authors": r.get("authorString"),
                "journal": (r.get("journalInfo") or {}).get("journal", {}).get("title")
                or (r.get("bookOrReportDetails") or {}).get("publisher"),
                "year": r.get("pubYear"),
                "is_preprint": r.get("source") == "PPR",
                "open_access": r.get("isOpenAccess"),
                "cited_by": r.get("citedByCount"),
                "abstract": r.get("abstractText"),
            }
            for r in data.get("resultList", {}).get("result", [])
        ]
        return out({"total_hits": data.get("hitCount"), "records": records})
    except Exception as exc:  # noqa: BLE001
        return fail("Europe PMC", exc)


@server.tool()
def get_full_text(pmcid: str, offset: int = 0, max_chars: int = 30000) -> str:
    """Read the open-access full text of a paper by PMCID (e.g. "PMC1234567").

    Returns plain text from character `offset`; call again with a larger offset
    to page through long papers. Only open-access papers are available.
    """
    try:
        pmcid = pmcid.strip().upper()
        if not pmcid.startswith("PMC"):
            pmcid = "PMC" + pmcid
        xml = get(f"{EPMC}/{pmcid}/fullTextXML").text
        root = ET.fromstring(xml)
        body = root.find(".//body")
        chunks = []
        for el in (body if body is not None else root).iter():
            if el.tag in ("title", "p", "caption"):
                text = " ".join("".join(el.itertext()).split())
                if text:
                    chunks.append(("\n## " + text) if el.tag == "title" else text)
        text = "\n".join(chunks)
        return out(
            {
                "pmcid": pmcid,
                "total_chars": len(text),
                "offset": offset,
                "text": text[offset : offset + max_chars],
                "more": offset + max_chars < len(text),
            },
            limit=max_chars + 2000,
        )
    except Exception as exc:  # noqa: BLE001
        return fail("Europe PMC full text", exc)


@server.tool()
def get_preprint(doi: str) -> str:
    """Look up a bioRxiv or medRxiv preprint by DOI.

    Returns every posted version with dates and abstract, and whether it has
    since been published in a journal (with that DOI). Use this to check
    whether a cited preprint was ever peer reviewed or was revised.
    """
    try:
        doi = _doi(doi)
        for srv in ("biorxiv", "medrxiv"):
            data = get(f"https://api.biorxiv.org/details/{srv}/{doi}").json()
            versions = data.get("collection", [])
            if versions:
                last = versions[-1]
                return out(
                    {
                        "server": srv,
                        "doi": doi,
                        "title": last.get("title"),
                        "authors": last.get("authors"),
                        "category": last.get("category"),
                        "versions": [
                            {"version": v.get("version"), "date": v.get("date")} for v in versions
                        ],
                        "published_doi": None
                        if last.get("published") in (None, "NA")
                        else last.get("published"),
                        "abstract": last.get("abstract"),
                    }
                )
        return out({"doi": doi, "found": False, "note": "Not on bioRxiv or medRxiv."})
    except Exception as exc:  # noqa: BLE001
        return fail("bioRxiv/medRxiv", exc)


def _oa_abstract(inv: dict | None) -> str | None:
    if not inv:
        return None
    words = sorted((pos, w) for w, positions in inv.items() for pos in positions)
    return " ".join(w for _, w in words)


def _oa_work(w: dict, with_abstract: bool = False) -> dict:
    rec = {
        "openalex_id": (w.get("id") or "").rsplit("/", 1)[-1],
        "doi": _doi(w["doi"]) if w.get("doi") else None,
        "title": w.get("title"),
        "year": w.get("publication_year"),
        "type": w.get("type"),
        "venue": ((w.get("primary_location") or {}).get("source") or {}).get("display_name"),
        "cited_by": w.get("cited_by_count"),
        "is_retracted": w.get("is_retracted"),
        "authors": [a["author"]["display_name"] for a in w.get("authorships", [])[:6]],
    }
    if with_abstract:
        rec["abstract"] = _oa_abstract(w.get("abstract_inverted_index"))
    return rec


@server.tool()
def search_openalex(
    query: str,
    max_results: int = 10,
    min_year: int | None = None,
    sort_by_citations: bool = False,
    from_date: str | None = None,
    to_date: str | None = None,
    max_year: int | None = None,
) -> str:
    """Search OpenAlex, which covers all fields (ML, statistics, chemistry), not just biomedicine.

    Use this for machine-learning and methods papers PubMed does not index,
    including arXiv preprints. Restrict by publication date with from_date and
    to_date ("YYYY-MM-DD") for a window of new work, or with min_year and
    max_year to look for older work (max_year alone finds papers up to that
    year). Returns DOI, venue, citation count, retraction flag and abstract.
    """
    try:
        params = {"search": query, "per-page": min(max_results, 50)}
        filters = []
        if from_date:
            filters.append(f"from_publication_date:{from_date}")
        elif min_year:
            filters.append(f"from_publication_date:{min_year}-01-01")
        if to_date:
            filters.append(f"to_publication_date:{to_date}")
        elif max_year:
            filters.append(f"to_publication_date:{max_year}-12-31")
        if filters:
            params["filter"] = ",".join(filters)
        if sort_by_citations:
            params["sort"] = "cited_by_count:desc"
        data = get(f"{OPENALEX}/works", _openalex_params(params)).json()
        return out(
            {
                "total_hits": data.get("meta", {}).get("count"),
                "records": [_oa_work(w, with_abstract=True) for w in data.get("results", [])],
            }
        )
    except Exception as exc:  # noqa: BLE001
        return fail("OpenAlex", exc)


@server.tool()
def get_citing_works(doi: str, max_results: int = 15, newest_first: bool = False) -> str:
    """List the works that cite a paper, by its DOI.

    Use this to find follow-ups, replications, failed replications and
    critiques of a claim. Default order is most-cited first.
    """
    try:
        work = get(f"{OPENALEX}/works/doi:{_doi(doi)}", _openalex_params({})).json()
        wid = work["id"].rsplit("/", 1)[-1]
        params = {
            "filter": f"cites:{wid}",
            "per-page": min(max_results, 50),
            "sort": "publication_date:desc" if newest_first else "cited_by_count:desc",
        }
        data = get(f"{OPENALEX}/works", _openalex_params(params)).json()
        return out(
            {
                "cited_work": _oa_work(work),
                "total_citing": data.get("meta", {}).get("count"),
                "citing": [_oa_work(w) for w in data.get("results", [])],
            }
        )
    except Exception as exc:  # noqa: BLE001
        return fail("OpenAlex", exc)


@server.tool()
def get_references(doi: str, max_results: int = 40) -> str:
    """List the works a paper cites (its reference list), most-cited first, by its DOI.

    Use this to walk backward from a new paper to the older work it builds
    on: the method it borrowed, the dataset it reused, the claim it answers.
    Pair with get_citing_works to walk forward.
    """
    try:
        work = get(f"{OPENALEX}/works/doi:{_doi(doi)}", _openalex_params({})).json()
        ids = [r.rsplit("/", 1)[-1] for r in work.get("referenced_works", [])]
        refs = []
        for i in range(0, min(len(ids), 200), 50):
            chunk = "|".join(ids[i : i + 50])
            data = get(
                f"{OPENALEX}/works",
                _openalex_params({"filter": f"openalex:{chunk}", "per-page": 50}),
            ).json()
            refs += data.get("results", [])
        refs.sort(key=lambda w: -(w.get("cited_by_count") or 0))
        return out(
            {
                "paper": _oa_work(work),
                "total_references": len(ids),
                "shown": min(len(refs), max_results),
                "references": [_oa_work(w) for w in refs[:max_results]],
            }
        )
    except Exception as exc:  # noqa: BLE001
        return fail("OpenAlex", exc)


@server.tool()
def find_author(name: str, max_results: int = 5) -> str:
    """Look up a researcher in OpenAlex by name, to get the author ID that get_author_works needs.

    Names are ambiguous: several people share most names, and one person can
    be split across records. Check the institution, fields and work count
    before trusting a match.
    """
    try:
        data = get(
            f"{OPENALEX}/authors", _openalex_params({"search": name, "per-page": min(max_results, 25)})
        ).json()
        return out(
            [
                {
                    "author_id": a["id"].rsplit("/", 1)[-1],
                    "name": a.get("display_name"),
                    "orcid": a.get("orcid"),
                    "institutions": [
                        i.get("display_name") for i in a.get("last_known_institutions") or []
                    ],
                    "works": a.get("works_count"),
                    "cited_by": a.get("cited_by_count"),
                    "fields": [t.get("display_name") for t in (a.get("topics") or [])[:5]],
                }
                for a in data.get("results", [])
            ]
        )
    except Exception as exc:  # noqa: BLE001
        return fail("OpenAlex", exc)


@server.tool()
def get_author_works(
    author_id: str,
    from_date: str | None = None,
    to_date: str | None = None,
    max_results: int = 15,
    sort_by_citations: bool = False,
) -> str:
    """List a researcher's works by OpenAlex author ID (from find_author or watch.yaml), newest first.

    Give from_date and to_date ("YYYY-MM-DD") for what they published in a
    window, or a to_date alone with sort_by_citations for their older,
    most-cited work. Returns each work with its abstract, venue, the author's
    position in the byline (first, middle, last) and the number of authors,
    so a senior-author paper can be told from a large consortium paper.
    """
    try:
        filters = [f"author.id:{author_id}"]
        if from_date:
            filters.append(f"from_publication_date:{from_date}")
        if to_date:
            filters.append(f"to_publication_date:{to_date}")
        data = get(
            f"{OPENALEX}/works",
            _openalex_params(
                {
                    "filter": ",".join(filters),
                    "per-page": min(max_results, 50),
                    "sort": "cited_by_count:desc" if sort_by_citations else "publication_date:desc",
                }
            ),
        ).json()
        records = []
        for w in data.get("results", []):
            rec = _oa_work(w, with_abstract=True)
            ships = w.get("authorships", [])
            rec["n_authors"] = len(ships)
            rec["position"] = next(
                (
                    a.get("author_position")
                    for a in ships
                    if ((a.get("author") or {}).get("id") or "").endswith(author_id)
                ),
                None,
            )
            rec["date"] = w.get("publication_date")
            records.append(rec)
        return out({"total_hits": data.get("meta", {}).get("count"), "records": records})
    except Exception as exc:  # noqa: BLE001
        return fail("OpenAlex", exc)


@server.tool()
def check_integrity(doi: str) -> str:
    """Check whether a paper was retracted, corrected, or flagged with an expression of concern.

    Combines Crossref update notices with the OpenAlex retraction flag. Run this
    on every paper a hypothesis leans on.
    """
    doi = _doi(doi)
    result: dict = {"doi": doi}
    try:
        msg = get(f"https://api.crossref.org/works/{doi}").json()["message"]
        result["title"] = (msg.get("title") or [None])[0]
        result["type"] = msg.get("type")
        result["notices_about_this_work"] = [
            {"type": u.get("type"), "doi": u.get("DOI"), "label": u.get("label")}
            for u in msg.get("updated-by", [])
        ]
        result["this_work_is_a_notice_about"] = [
            {"type": u.get("type"), "doi": u.get("DOI")} for u in msg.get("update-to", [])
        ]
        result["is_preprint_of"] = [
            r.get("id") for r in (msg.get("relation") or {}).get("is-preprint-of", [])
        ]
    except Exception as exc:  # noqa: BLE001
        result["crossref_error"] = f"Crossref lookup FAILED: {exc}"
    try:
        w = get(
            f"{OPENALEX}/works/doi:{doi}",
            _openalex_params({"select": "id,is_retracted,cited_by_count,type"}),
        ).json()
        result["openalex_is_retracted"] = w.get("is_retracted")
        result["cited_by"] = w.get("cited_by_count")
    except Exception as exc:  # noqa: BLE001
        result["openalex_error"] = f"OpenAlex lookup FAILED: {exc}"
    return out(result)


# ---------------------------------------------------------------- Semantic Scholar
S2 = "https://api.semanticscholar.org/graph/v1"


# Switched off on 2026-11-18 at the user's request (searches were refused
# without a key). Set ENABLE_SEMANTIC_SCHOLAR=1 in .env to register the tools.
def _s2_tool(fn):
    if os.environ.get("ENABLE_SEMANTIC_SCHOLAR") == "1":
        return server.tool()(fn)
    return fn


def _s2_get(path: str, params: dict):
    key = os.environ.get("S2_API_KEY")
    headers = {"x-api-key": key} if key else {}
    last = None
    for attempt in range(3):  # the keyless pool is shared and often returns 429
        try:
            return get(f"{S2}/{path}", params, headers=headers).json()
        except Exception as exc:  # noqa: BLE001
            last = exc
            if "429" not in str(exc):
                break
            import time

            time.sleep(2 + 3 * attempt)
    raise RuntimeError(
        f"{last}. Without S2_API_KEY in .env, Semantic Scholar shares one rate "
        "limit with all anonymous users; a free key removes most 429 errors."
    )


@_s2_tool
def search_semantic_scholar(query: str, max_results: int = 10, min_year: int | None = None) -> str:
    """Search Semantic Scholar. Returns a one-sentence machine summary (tldr) where one exists,
    citation and influential-citation counts, and DOI / arXiv / PubMed IDs.

    Strong on computer science and arXiv, which PubMed does not cover.
    """
    try:
        params = {
            "query": query,
            "limit": min(max_results, 50),
            "fields": "title,year,venue,externalIds,citationCount,influentialCitationCount,"
            "publicationTypes,tldr,abstract",
        }
        if min_year:
            params["year"] = f"{min_year}-"
        data = _s2_get("paper/search", params)
        return out(
            {
                "total_hits": data.get("total"),
                "records": [
                    {
                        "title": p.get("title"),
                        "year": p.get("year"),
                        "venue": p.get("venue"),
                        "ids": p.get("externalIds"),
                        "cited_by": p.get("citationCount"),
                        "influential_citations": p.get("influentialCitationCount"),
                        "types": p.get("publicationTypes"),
                        "tldr": (p.get("tldr") or {}).get("text"),
                        "abstract": p.get("abstract"),
                    }
                    for p in data.get("data", [])
                ],
            }
        )
    except Exception as exc:  # noqa: BLE001
        return fail("Semantic Scholar", exc)


@_s2_tool
def get_citation_contexts(
    paper_id: str, max_results: int = 30, offset: int = 0, only_with_context: bool = True
) -> str:
    """Show the sentences in which later papers cite a given paper.

    paper_id is "DOI:10.xxxx/...", "ARXIV:2605.27905", "PMID:12345" or a
    Semantic Scholar ID. Each citing paper comes with the passage around the
    citation and its intent (background, methodology, result). Use this to see
    whether a paper is cited as support, as a method, or as something later
    work failed to reproduce or argued against. Contexts exist only where
    Semantic Scholar has the citing paper's full text, so many are empty.
    """
    try:
        data = _s2_get(
            f"paper/{paper_id}/citations",
            {
                "limit": min(max_results * 4 if only_with_context else max_results, 400),
                "offset": offset,
                "fields": "contexts,intents,isInfluential,citingPaper.title,"
                "citingPaper.year,citingPaper.externalIds,citingPaper.venue",
            },
        )
        items = data.get("data", [])
        fetched = len(items)
        if only_with_context:
            items = [c for c in items if c.get("contexts")]
        return out(
            {
                "citations_examined": fetched,
                "with_context": len(items),
                "next_offset": data.get("next"),
                "citing": [
                    {
                        "title": (c.get("citingPaper") or {}).get("title"),
                        "year": (c.get("citingPaper") or {}).get("year"),
                        "venue": (c.get("citingPaper") or {}).get("venue"),
                        "ids": (c.get("citingPaper") or {}).get("externalIds"),
                        "influential": c.get("isInfluential"),
                        "intents": c.get("intents"),
                        "contexts": c.get("contexts"),
                    }
                    for c in items[:max_results]
                ],
            }
        )
    except Exception as exc:  # noqa: BLE001
        return fail("Semantic Scholar", exc)


# ---------------------------------------------------------------- Zotero (the user's own library)
def _zotero():
    key = os.environ.get("ZOTERO_API_KEY")
    lib = os.environ.get("ZOTERO_LIBRARY_ID")
    if not (key and lib):
        return None, None
    kind = "groups" if os.environ.get("ZOTERO_LIBRARY_TYPE", "user") == "group" else "users"
    return f"https://api.zotero.org/{kind}/{lib}", {"Zotero-API-Key": key, "Zotero-API-Version": "3"}


_ZOTERO_HOW = (
    "Create a read-only key at https://www.zotero.org/settings/keys; the same "
    "page shows your numeric userID. Put ZOTERO_API_KEY and ZOTERO_LIBRARY_ID "
    "in .env (and ZOTERO_LIBRARY_TYPE=group for a group library)."
)


def _zitem(i: dict) -> dict:
    d = i.get("data", {})
    return {
        "key": d.get("key"),
        "type": d.get("itemType"),
        "title": d.get("title"),
        "creators": [
            c.get("lastName") or c.get("name") for c in d.get("creators", [])[:6]
        ],
        "date": d.get("date"),
        "publication": d.get("publicationTitle") or d.get("repository"),
        "doi": d.get("DOI"),
        "url": d.get("url"),
        "tags": [t.get("tag") for t in d.get("tags", [])],
        "collections": d.get("collections"),
        "abstract": d.get("abstractNote"),
        "n_children": (i.get("meta") or {}).get("numChildren"),
    }


@server.tool()
def zotero_search(query: str, max_results: int = 15, full_text: bool = False, tag: str | None = None) -> str:
    """Search the user's own Zotero library: what they have already collected and read.

    Searches title, creator and year; set full_text to search indexed PDF text
    and notes as well. Presence in the library means the user saved the paper,
    not that it is right. Use zotero_notes for the user's own notes on an item.
    """
    base, headers = _zotero()
    if not base:
        return not_configured("Zotero", ["ZOTERO_API_KEY", "ZOTERO_LIBRARY_ID"], _ZOTERO_HOW)
    try:
        params = {
            "q": query,
            "qmode": "everything" if full_text else "titleCreatorYear",
            "limit": min(max_results, 50),
            "itemType": "-attachment || note",
            "sort": "dateModified",
        }
        if tag:
            params["tag"] = tag
        resp = get(f"{base}/items", params, headers=headers)
        return out(
            {
                "total_hits": resp.headers.get("Total-Results"),
                "records": [_zitem(i) for i in resp.json()],
            }
        )
    except Exception as exc:  # noqa: BLE001
        return fail("Zotero", exc)


@server.tool()
def zotero_notes(item_key: str) -> str:
    """Read the user's notes and annotations attached to one Zotero item (key from zotero_search)."""
    base, headers = _zotero()
    if not base:
        return not_configured("Zotero", ["ZOTERO_API_KEY", "ZOTERO_LIBRARY_ID"], _ZOTERO_HOW)
    try:
        kids = get(f"{base}/items/{item_key}/children", {"limit": 100}, headers=headers).json()
        notes = []
        for k in kids:
            d = k.get("data", {})
            if d.get("itemType") == "note":
                notes.append({"note": re.sub(r"<[^>]+>", " ", d.get("note", "")).strip()})
            elif d.get("itemType") == "annotation":
                notes.append(
                    {"highlight": d.get("annotationText"), "comment": d.get("annotationComment")}
                )
        return out({"item": item_key, "notes": notes, "attachments": sum(1 for k in kids if k.get("data", {}).get("itemType") == "attachment")})
    except Exception as exc:  # noqa: BLE001
        return fail("Zotero", exc)


if __name__ == "__main__":
    server.run("stdio")
