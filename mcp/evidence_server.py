"""Evidence MCP server: external data sources used to validate hypotheses.

Open Targets, ChEMBL, PubChem, GEO, ArrayExpress, TCGA/GDC, cBioPortal,
ClinicalTrials.gov, CELLxGENE Discover, plus the local
dataset registry (datasets.yaml) for bulk data such as DepMap, PRISM and CTRP.

Run over stdio:  .venv/bin/python mcp/evidence_server.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import yaml  # noqa: E402
from mcp.server.mcpserver import MCPServer  # noqa: E402

from _http import fail, get, ncbi_get, out, post_json  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
server = MCPServer(
    "evidence",
    instructions=(
        "External data sources for testing hypotheses. Results are records from "
        "public databases; report accession numbers and IDs with every claim. "
        "A tool error is a failed lookup, not evidence that nothing exists."
    ),
)

OT = "https://api.platform.opentargets.org/api/v4/graphql"
CHEMBL = "https://www.ebi.ac.uk/chembl/api/data"
PUBCHEM = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"


# ---------------------------------------------------------------- local registry
@server.tool()
def list_datasets() -> str:
    """List the registered validation datasets and linked repositories.

    Reads datasets.yaml and repos.yaml in the co-scientist repo. For each
    dataset: what it is, how it is accessed (local path, API tool, or another
    repo's registry) and whether its local path currently exists. Call this
    first when designing a validation test.
    """
    try:
        result = {}
        for name in ("datasets.yaml", "repos.yaml"):
            path = ROOT / name
            data = yaml.safe_load(path.read_text()) if path.exists() else {}
            for entries in (data or {}).values():
                for e in entries if isinstance(entries, list) else []:
                    if not isinstance(e, dict):
                        continue  # e.g. the list of allowed private repo names
                    p = e.get("path")
                    if p:
                        e["path_exists"] = Path(os.path.expanduser(p)).exists()
            result[name] = data
        return out(result)
    except Exception as exc:  # noqa: BLE001
        return fail("dataset registry", exc)


# ---------------------------------------------------------------- Open Targets
@server.tool()
def opentargets_search(query: str, entity: str = "target", max_results: int = 5) -> str:
    """Resolve a name to an Open Targets ID. entity is "target", "disease" or "drug".

    Targets resolve to Ensembl gene IDs, diseases to EFO/MONDO IDs, drugs to ChEMBL IDs.
    """
    try:
        q = (
            "query($q:String!,$e:[String!]!,$n:Int!){search(queryString:$q,entityNames:$e,"
            "page:{index:0,size:$n}){total hits{id name entity description}}}"
        )
        data = post_json(
            OT, {"query": q, "variables": {"q": query, "e": [entity], "n": max_results}}
        ).json()
        return out(data)
    except Exception as exc:  # noqa: BLE001
        return fail("Open Targets", exc)


@server.tool()
def opentargets_graphql(query: str, variables: dict | None = None) -> str:
    """Run a GraphQL query against the Open Targets Platform API.

    Use for target-disease association scores, drug mechanisms of action,
    known drugs for a target, tractability and genetic evidence. The schema
    changes between releases: if a field errors, introspect it first, e.g.
    {__type(name:"Target"){fields{name}}}. GraphQL errors are returned as-is.
    """
    try:
        from _http import _client

        # GraphQL reports schema errors in the body with a 4xx status; return them.
        resp = _client.post(OT, json={"query": query, "variables": variables or {}})
        if resp.headers.get("content-type", "").startswith("application/json"):
            return out(resp.json())
        resp.raise_for_status()
        return out({"status": resp.status_code, "body": resp.text[:2000]})
    except Exception as exc:  # noqa: BLE001
        return fail("Open Targets", exc)


# ---------------------------------------------------------------- ChEMBL
@server.tool()
def chembl_search_molecule(name: str, max_results: int = 5) -> str:
    """Find a compound in ChEMBL by name or synonym. Returns ChEMBL ID, max clinical phase, type."""
    try:
        data = get(
            f"{CHEMBL}/molecule/search.json", {"q": name, "limit": max_results}
        ).json()
        return out(
            [
                {
                    "chembl_id": m.get("molecule_chembl_id"),
                    "pref_name": m.get("pref_name"),
                    "max_phase": m.get("max_phase"),
                    "molecule_type": m.get("molecule_type"),
                    "first_approval": m.get("first_approval"),
                    "inchi_key": (m.get("molecule_structures") or {}).get("standard_inchi_key"),
                    "synonyms": sorted(
                        {s["molecule_synonym"] for s in m.get("molecule_synonyms", [])}
                    )[:8],
                }
                for m in data.get("molecules", [])
            ]
        )
    except Exception as exc:  # noqa: BLE001
        return fail("ChEMBL", exc)


@server.tool()
def chembl_mechanisms(chembl_id: str) -> str:
    """Curated mechanisms of action for a compound (ChEMBL ID): target, action type, references."""
    try:
        # Mechanisms are often filed under a salt form, so match the given ID
        # both as the molecule itself and as the parent of its salts.
        found: dict = {}
        for field in ("molecule_chembl_id", "parent_molecule_chembl_id"):
            data = get(f"{CHEMBL}/mechanism.json", {field: chembl_id, "limit": 50}).json()
            for m in data.get("mechanisms", []):
                found[m.get("mec_id")] = m
        return out(
            [
                {
                    "mechanism": m.get("mechanism_of_action"),
                    "filed_under": m.get("molecule_chembl_id"),
                    "action_type": m.get("action_type"),
                    "target_chembl_id": m.get("target_chembl_id"),
                    "direct_interaction": m.get("direct_interaction"),
                    "refs": [
                        f"{r.get('ref_type')}:{r.get('ref_id')}"
                        for r in m.get("mechanism_refs", [])
                    ],
                }
                for m in found.values()
            ]
        )
    except Exception as exc:  # noqa: BLE001
        return fail("ChEMBL", exc)


@server.tool()
def chembl_activities(
    chembl_id: str,
    target_chembl_id: str | None = None,
    standard_type: str | None = None,
    max_results: int = 50,
) -> str:
    """Measured bioactivities for a compound, most potent first.

    Optionally restrict to one target (ChEMBL target ID) or one measurement
    type such as "IC50", "Ki", "Kd", "EC50". Use this to check whether a
    claimed on-target effect is plausible at the dose used, and to find
    off-targets hit at similar potency.
    """
    try:
        params = {
            "molecule_chembl_id": chembl_id,
            "pchembl_value__isnull": "false",
            "order_by": "-pchembl_value",
            "limit": min(max_results, 200),
        }
        if target_chembl_id:
            params["target_chembl_id"] = target_chembl_id
        if standard_type:
            params["standard_type"] = standard_type
        data = get(f"{CHEMBL}/activity.json", params).json()
        return out(
            {
                "total": data.get("page_meta", {}).get("total_count"),
                "activities": [
                    {
                        "target": a.get("target_pref_name"),
                        "target_chembl_id": a.get("target_chembl_id"),
                        "organism": a.get("target_organism"),
                        "type": a.get("standard_type"),
                        "value": a.get("standard_value"),
                        "units": a.get("standard_units"),
                        "pchembl": a.get("pchembl_value"),
                        "assay_type": a.get("assay_type"),
                        "assay": a.get("assay_description"),
                        "document": a.get("document_chembl_id"),
                    }
                    for a in data.get("activities", [])
                ],
            }
        )
    except Exception as exc:  # noqa: BLE001
        return fail("ChEMBL", exc)


# ---------------------------------------------------------------- PubChem
@server.tool()
def pubchem_compound(name_or_cid: str) -> str:
    """Resolve a compound name or CID in PubChem: CID, formula, weight, InChIKey, SMILES, synonyms."""
    try:
        ns = "cid" if name_or_cid.strip().isdigit() else "name"
        ident = quote(name_or_cid.strip(), safe="")
        props = get(
            f"{PUBCHEM}/compound/{ns}/{ident}/property/"
            "MolecularFormula,MolecularWeight,InChIKey,IsomericSMILES,IUPACName,XLogP/JSON"
        ).json()["PropertyTable"]["Properties"]
        result = {"matches": props}
        try:
            syn = get(f"{PUBCHEM}/compound/cid/{props[0]['CID']}/synonyms/JSON").json()
            result["synonyms_of_first_match"] = syn["InformationList"]["Information"][0][
                "Synonym"
            ][:15]
        except Exception:  # noqa: BLE001
            result["synonyms_of_first_match"] = "lookup failed"
        return out(result)
    except Exception as exc:  # noqa: BLE001
        return fail("PubChem", exc)


# ---------------------------------------------------------------- GEO / ArrayExpress
@server.tool()
def search_geo(query: str, max_results: int = 10, series_only: bool = True) -> str:
    """Search NCBI GEO for expression datasets. Supports Entrez syntax, e.g. "organoid AND Homo sapiens[orgn]".

    Returns accession (GSE), title, summary, organism, platform, sample count,
    data type and linked PubMed IDs.
    """
    try:
        term = f"({query}) AND gse[entry type]" if series_only else query
        found = ncbi_get(
            "esearch.fcgi",
            {"db": "gds", "term": term, "retmode": "json", "retmax": min(max_results, 50)},
        ).json()["esearchresult"]
        ids = found.get("idlist", [])
        records = []
        if ids:
            summ = ncbi_get(
                "esummary.fcgi", {"db": "gds", "id": ",".join(ids), "retmode": "json"}
            ).json()["result"]
            for i in ids:
                r = summ.get(i, {})
                records.append(
                    {
                        "accession": r.get("accession"),
                        "title": r.get("title"),
                        "summary": (r.get("summary") or "")[:700],
                        "organism": r.get("taxon"),
                        "type": r.get("gdstype"),
                        "platform": r.get("gpl"),
                        "n_samples": r.get("n_samples"),
                        "date": r.get("pdat"),
                        "pubmed_ids": r.get("pubmedids"),
                        "ftp": r.get("ftplink"),
                    }
                )
        return out({"total_hits": int(found.get("count", 0)), "records": records})
    except Exception as exc:  # noqa: BLE001
        return fail("GEO", exc)


@server.tool()
def search_arrayexpress(query: str, max_results: int = 10) -> str:
    """Search ArrayExpress (EMBL-EBI BioStudies) for functional genomics studies. Returns E-MTAB/E-GEOD accessions."""
    try:
        data = get(
            "https://www.ebi.ac.uk/biostudies/api/v1/arrayexpress/search",
            {"query": query, "pageSize": min(max_results, 50)},
        ).json()
        return out(
            {
                "total_hits": data.get("totalHits"),
                "records": [
                    {
                        "accession": h.get("accession"),
                        "title": h.get("title"),
                        "released": h.get("release_date"),
                        "files": h.get("files"),
                        "url": f"https://www.ebi.ac.uk/biostudies/arrayexpress/studies/{h.get('accession')}",
                    }
                    for h in data.get("hits", [])
                ],
            }
        )
    except Exception as exc:  # noqa: BLE001
        return fail("ArrayExpress", exc)


# ---------------------------------------------------------------- TCGA / GDC
@server.tool()
def gdc_projects(program: str = "TCGA") -> str:
    """List projects in the NCI Genomic Data Commons for a program (TCGA, TARGET, CPTAC, HCMI, ...).

    Returns project ID, name, primary sites, disease types and case counts per
    data category, so you can see which cohorts could test a hypothesis. HCMI
    holds patient-derived cancer models including organoids.
    """
    try:
        import json as _json

        filters = {"op": "=", "content": {"field": "program.name", "value": program}}
        data = get(
            "https://api.gdc.cancer.gov/projects",
            {
                "filters": _json.dumps(filters),
                "size": 200,
                "fields": "project_id,name,primary_site,disease_type,summary.case_count,"
                "summary.data_categories.data_category,summary.data_categories.case_count",
            },
        ).json()["data"]["hits"]
        return out(
            [
                {
                    "project_id": p.get("project_id"),
                    "name": p.get("name"),
                    "primary_site": p.get("primary_site"),
                    "disease_type": p.get("disease_type"),
                    "cases": (p.get("summary") or {}).get("case_count"),
                    "cases_by_data_category": {
                        c["data_category"]: c["case_count"]
                        for c in (p.get("summary") or {}).get("data_categories", [])
                    },
                }
                for p in data
            ]
        )
    except Exception as exc:  # noqa: BLE001
        return fail("GDC", exc)


# ---------------------------------------------------------------- cBioPortal
CBIO = "https://www.cbioportal.org/api"


@server.tool()
def cbioportal_studies(keyword: str, max_results: int = 15) -> str:
    """Search cBioPortal cancer genomics studies by keyword (cancer type, "organoid", a drug, a consortium).

    Returns study ID, description, sample counts by data type and PubMed ID.
    Patient cohorts here often carry treatment and outcome fields that TCGA
    lacks; check them with cbioportal_clinical_attributes.
    """
    try:
        data = get(
            f"{CBIO}/studies",
            {"keyword": keyword, "projection": "DETAILED", "pageSize": min(max_results, 50)},
        ).json()
        return out(
            [
                {
                    "study_id": s.get("studyId"),
                    "name": s.get("name"),
                    "description": (s.get("description") or "")[:400],
                    "cancer_type": (s.get("cancerType") or {}).get("name") or s.get("cancerTypeId"),
                    "pmid": s.get("pmid"),
                    "samples": s.get("allSampleCount"),
                    "with_mrna": (s.get("mrnaRnaSeqV2SampleCount") or 0)
                    + (s.get("mrnaRnaSeqSampleCount") or 0)
                    + (s.get("mrnaMicroarraySampleCount") or 0),
                    "with_mutations": s.get("sequencedSampleCount"),
                    "with_cna": s.get("cnaSampleCount"),
                    "with_treatment_data": s.get("treatmentCount"),
                }
                for s in data
            ]
        )
    except Exception as exc:  # noqa: BLE001
        return fail("cBioPortal", exc)


@server.tool()
def cbioportal_clinical_attributes(study_id: str) -> str:
    """List the clinical fields a cBioPortal study records (e.g. treatment, response, survival).

    Use this to decide whether a cohort can test a drug-response claim before
    planning a validation on it.
    """
    try:
        data = get(
            f"{CBIO}/studies/{study_id}/clinical-attributes",
            {"projection": "SUMMARY", "pageSize": 500},
        ).json()
        return out(
            {
                "study_id": study_id,
                "n_attributes": len(data),
                "attributes": [
                    {
                        "id": a.get("clinicalAttributeId"),
                        "name": a.get("displayName"),
                        "level": "patient" if a.get("patientAttribute") else "sample",
                        "type": a.get("datatype"),
                    }
                    for a in data
                ],
            }
        )
    except Exception as exc:  # noqa: BLE001
        return fail("cBioPortal", exc)


# ---------------------------------------------------------------- ClinicalTrials.gov
@server.tool()
def search_clinical_trials(
    intervention: str | None = None,
    condition: str | None = None,
    term: str | None = None,
    with_results_only: bool = False,
    max_results: int = 15,
) -> str:
    """Search ClinicalTrials.gov. Give an intervention (drug), a condition, a free-text term, or any mix.

    Returns NCT ID, title, status, phase, enrolment, dates, why it stopped if
    it did, and whether results are posted. Use this to check whether a
    drug-indication claim has been tried in patients, and how it ended:
    terminated and withdrawn trials are evidence too.
    """
    try:
        params = {
            "pageSize": min(max_results, 50),
            "countTotal": "true",
            "fields": "NCTId,BriefTitle,OverallStatus,WhyStopped,Phase,EnrollmentCount,"
            "StartDate,PrimaryCompletionDate,HasResults,Condition,InterventionName,LeadSponsorName",
        }
        if intervention:
            params["query.intr"] = intervention
        if condition:
            params["query.cond"] = condition
        if term:
            params["query.term"] = term
        if with_results_only:
            params["aggFilters"] = "results:with"
        data = get("https://clinicaltrials.gov/api/v2/studies", params).json()
        records = []
        for s in data.get("studies", []):
            ps = s.get("protocolSection", {})
            st = ps.get("statusModule", {})
            records.append(
                {
                    "nct_id": ps.get("identificationModule", {}).get("nctId"),
                    "title": ps.get("identificationModule", {}).get("briefTitle"),
                    "status": st.get("overallStatus"),
                    "why_stopped": st.get("whyStopped"),
                    "phase": ps.get("designModule", {}).get("phases"),
                    "enrollment": (ps.get("designModule", {}).get("enrollmentInfo") or {}).get("count"),
                    "start": (st.get("startDateStruct") or {}).get("date"),
                    "primary_completion": (st.get("primaryCompletionDateStruct") or {}).get("date"),
                    "has_results": s.get("hasResults"),
                    "conditions": ps.get("conditionsModule", {}).get("conditions"),
                    "interventions": [
                        i.get("name")
                        for i in ps.get("armsInterventionsModule", {}).get("interventions", [])
                    ],
                    "sponsor": (ps.get("sponsorCollaboratorsModule", {}).get("leadSponsor") or {}).get("name"),
                }
            )
        return out({"total_hits": data.get("totalCount"), "records": records})
    except Exception as exc:  # noqa: BLE001
        return fail("ClinicalTrials.gov", exc)


@server.tool()
def get_clinical_trial(nct_id: str) -> str:
    """Full record for one trial: design, arms, primary outcomes, and posted results where they exist
    (outcome measures with values per arm, and serious adverse event counts)."""
    try:
        s = get(f"https://clinicaltrials.gov/api/v2/studies/{nct_id.strip().upper()}").json()
        ps = s.get("protocolSection", {})
        rs = s.get("resultsSection") or {}
        outcomes = []
        for m in (rs.get("outcomeMeasuresModule") or {}).get("outcomeMeasures", [])[:12]:
            groups = {g.get("id"): g.get("title") for g in m.get("groups", [])}
            values = []
            for c in m.get("classes", [])[:6]:
                for cat in c.get("categories", [])[:4]:
                    for v in cat.get("measurements", []):
                        values.append(
                            {
                                "arm": groups.get(v.get("groupId")),
                                "class": c.get("title"),
                                "value": v.get("value"),
                                "lower": v.get("lowerLimit"),
                                "upper": v.get("upperLimit"),
                            }
                        )
            outcomes.append(
                {
                    "type": m.get("type"),
                    "title": m.get("title"),
                    "unit": m.get("unitOfMeasure"),
                    "param": m.get("paramType"),
                    "values": values,
                    "analyses": [
                        {"p": a.get("pValue"), "method": a.get("statisticalMethod"),
                         "estimate": a.get("paramValue"), "ci": [a.get("ciLowerLimit"), a.get("ciUpperLimit")]}
                        for a in m.get("analyses", [])[:4]
                    ],
                }
            )
        return out(
            {
                "nct_id": nct_id,
                "title": ps.get("identificationModule", {}).get("officialTitle"),
                "status": ps.get("statusModule", {}).get("overallStatus"),
                "why_stopped": ps.get("statusModule", {}).get("whyStopped"),
                "design": ps.get("designModule"),
                "arms": ps.get("armsInterventionsModule", {}).get("armGroups"),
                "primary_outcomes": ps.get("outcomesModule", {}).get("primaryOutcomes"),
                "eligibility_summary": (ps.get("eligibilityModule", {}).get("eligibilityCriteria") or "")[:1500],
                "summary": ps.get("descriptionModule", {}).get("briefSummary"),
                "has_results": s.get("hasResults"),
                "results": outcomes or None,
                "serious_adverse_events_by_arm": [
                    {"arm": g.get("title"), "affected": g.get("seriousNumAffected"), "at_risk": g.get("seriousNumAtRisk")}
                    for g in (rs.get("adverseEventsModule") or {}).get("eventGroups", [])
                ] or None,
            }
        )
    except Exception as exc:  # noqa: BLE001
        return fail("ClinicalTrials.gov", exc)


# ---------------------------------------------------------------- CELLxGENE Discover
_cxg_cache: list | None = None


def _labels(items) -> list[str]:
    return [i.get("label") for i in (items or []) if isinstance(i, dict) and i.get("label")]


@server.tool()
def search_cellxgene(query: str, organism: str | None = "Homo sapiens", max_results: int = 15) -> str:
    """Search CZ CELLxGENE Discover for public single-cell datasets.

    Every word in the query must appear somewhere in a dataset's title, its
    collection name, or its tissue, tissue type (tissue / organoid / cell
    culture), disease, assay or cell type labels, e.g. "colon organoid",
    "lung adenocarcinoma 10x". Returns cell counts, tissues, diseases, assays,
    the publication DOI and h5ad download links, largest first. These are
    independent single-cell data for testing model claims on tissue a model
    has not seen. The first call in a session takes about ten seconds.
    """
    global _cxg_cache
    try:
        if _cxg_cache is None:
            _cxg_cache = get(
                "https://api.cellxgene.cziscience.com/curation/v1/datasets", timeout=180.0
            ).json()
        words = query.lower().split()
        hits = []
        for d in _cxg_cache:
            orgs = _labels(d.get("organism"))
            if organism and organism not in orgs:
                continue
            tissue_types = sorted(
                {t.get("tissue_type") for t in d.get("tissue") or [] if t.get("tissue_type")}
            )
            fields = {
                "tissue": _labels(d.get("tissue")),
                "disease": _labels(d.get("disease")),
                "assay": _labels(d.get("assay")),
                "cell_type": _labels(d.get("cell_type")),
            }
            text = " ".join(
                [d.get("title") or "", d.get("collection_name") or "", " ".join(tissue_types)]
                + [" ".join(v) for v in fields.values()]
            ).lower()
            if all(w in text for w in words):
                hits.append(
                    {
                        "dataset_id": d.get("dataset_id"),
                        "title": d.get("title"),
                        "collection": d.get("collection_name"),
                        "doi": d.get("collection_doi"),
                        "cells": d.get("cell_count"),
                        "primary_cells": d.get("primary_cell_count"),
                        "organism": orgs,
                        "tissue": fields["tissue"][:8],
                        "tissue_type": tissue_types,
                        "disease": fields["disease"][:8],
                        "assay": fields["assay"],
                        "n_cell_types": len(fields["cell_type"]),
                        "n_donors": len(d.get("donor_id") or []),
                        "perturbations": d.get("perturbation_types"),
                        "downloads": [
                            {"url": a.get("url"), "gb": round((a.get("filesize") or 0) / 1e9, 2)}
                            for a in d.get("assets") or []
                            if a.get("filetype") == "H5AD"
                        ],
                    }
                )
        hits.sort(key=lambda h: -(h["cells"] or 0))
        return out({"total_hits": len(hits), "records": hits[:max_results]})
    except Exception as exc:  # noqa: BLE001
        return fail("CELLxGENE", exc)


if __name__ == "__main__":
    server.run("stdio")
