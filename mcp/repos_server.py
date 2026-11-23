"""Repos MCP server: read the user's GitHub repositories without cloning them.

Public repos work with no setup (60 requests an hour). Private repos, code
search and a 5,000-an-hour limit need GITHUB_TOKEN in <repo>/.env: a
fine-grained personal access token with read-only "Contents" and "Metadata".
Every tool is read-only.

Run over stdio:  .venv/bin/python mcp/repos_server.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import yaml  # noqa: E402
from mcp.server.mcpserver import MCPServer  # noqa: E402

from _http import _client, fail, get, not_configured, out  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.github.com"
server = MCPServer(
    "repos",
    instructions=(
        "Read-only access to the user's GitHub repositories. Cite files as "
        "owner/repo:path@ref. Code on a branch or in a working tree is a claim "
        "in progress, not a result. A tool error is a failed lookup."
    ),
)

_TOKEN_HOW = (
    "Create a fine-grained personal access token at "
    "https://github.com/settings/personal-access-tokens with read-only "
    "'Contents' and 'Metadata' permission on the repos to expose, and put "
    "GITHUB_TOKEN=<token> in .env."
)


_last_owner: str | None = None  # owner of the repo the current call is about


def _headers(raw: bool = False) -> dict:
    h = {
        "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    # A fine-grained token covers one owner. GITHUB_TOKEN_<OWNER> (owner upper-
    # cased, "-" as "_") is used for that owner's repos; GITHUB_TOKEN otherwise.
    tok = None
    if _last_owner:
        tok = os.environ.get("GITHUB_TOKEN_" + _last_owner.upper().replace("-", "_"))
    tok = tok or os.environ.get("GITHUB_TOKEN")
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


def _owner() -> str | None:
    try:
        return (yaml.safe_load((ROOT / "repos.yaml").read_text()) or {}).get("github_owner")
    except Exception:  # noqa: BLE001
        return None


def _allow() -> list[str]:
    try:
        cfg = yaml.safe_load((ROOT / "repos.yaml").read_text()) or {}
        return [str(p).lower() for p in cfg.get("github_private_allow") or []]
    except Exception:  # noqa: BLE001
        return []


def _private_allowed(full: str) -> bool:
    from fnmatch import fnmatch

    return any(fnmatch(full.lower(), pat) for pat in _allow())


_visibility: dict[str, bool] = {}


def _full(repo: str) -> str:
    """Resolve a repo name and refuse private repos that are not on the allowlist.

    The token may be able to see far more than the co-scientist should read
    (lab administration, keys, other people's unpublished work), so private
    repos are closed unless repos.yaml lists them under github_private_allow.
    """
    if "/" not in repo:
        owner = _owner()
        if not owner:
            raise ValueError("give the repo as owner/name, or set github_owner in repos.yaml")
        repo = f"{owner}/{repo}"
    global _last_owner
    _last_owner = repo.split("/", 1)[0]
    key = repo.lower()
    if key not in _visibility:
        resp = _client.get(f"{API}/repos/{repo}", headers=_headers())
        if resp.status_code == 404:
            owner_var = "GITHUB_TOKEN_" + _last_owner.upper().replace("-", "_")
            raise LookupError(
                f"{repo} was not found, or the configured token cannot see it. If "
                "it is private: a fine-grained token only reaches the repos "
                "selected for it, under one owner. Ask the user to add this repo "
                f"to the token, or for another owner's repo to set {owner_var} in .env"
            )
        resp.raise_for_status()
        _visibility[key] = bool(resp.json().get("private"))
    if _visibility[key] and not _private_allowed(repo):
        raise PermissionError(
            f"{repo} is a private repo that is not on the allowlist. This is a "
            "deliberate restriction, not a failure: do not look for another way "
            "to read it. If it is needed, ask the user to add it to "
            "github_private_allow in repos.yaml"
        )
    return repo


@server.tool()
def github_list_repos(
    owner: str | None = None,
    name_contains: str | None = None,
    visibility: str = "all",
    include_forks: bool = True,
    max_results: int = 150,
) -> str:
    """List GitHub repositories, most recently pushed first, one line each.

    With no owner: if a token is configured, lists every repo the token can
    see (the user's own, collaborations and organisation repos), private ones
    included; otherwise lists the public repos of the `github_owner` in
    repos.yaml. The `scope` field says which happened. Narrow a long list with
    name_contains (case-insensitive substring of owner/name or description)
    or visibility ("all", "private" or "public").
    """
    global _last_owner
    _last_owner = None
    try:
        authed = bool(os.environ.get("GITHUB_TOKEN"))
        if owner is None and authed:
            url, params, scope = f"{API}/user/repos", {"affiliation": "owner,collaborator,organization_member"}, "all repos visible to the token, including private"
        else:
            owner = owner or _owner()
            if not owner:
                raise ValueError("no owner given and no github_owner in repos.yaml")
            url, params, scope = f"{API}/users/{owner}/repos", {}, f"public repos of {owner} only"
        repos, page = [], 1
        while page <= 10:
            batch = get(url, {**params, "per_page": 100, "sort": "pushed", "page": page}, headers=_headers()).json()
            repos += batch
            if len(batch) < 100:
                break
            page += 1
        needle = (name_contains or "").lower()
        kept = [
            r
            for r in repos
            if (include_forks or not r["fork"])
            and (visibility == "all" or (visibility == "private") == r["private"])
            and (not needle or needle in f"{r['full_name']} {r.get('description') or ''}".lower())
        ]
        hidden = [r for r in kept if r["private"] and not _private_allowed(r["full_name"])]
        kept = [r for r in kept if not (r["private"] and not _private_allowed(r["full_name"]))]
        return out(
            {
                "scope": scope,
                "total_visible": len(repos),
                "matching": len(kept),
                "private_repos_hidden": len(hidden),
                "note": "Private repos are listed and readable only if repos.yaml "
                "names them under github_private_allow.",
                "shown": min(len(kept), max_results),
                "repos": [
                    f"{r['full_name']} | {'private' if r['private'] else 'public'}"
                    f"{' fork' if r['fork'] else ''} | pushed {(r.get('pushed_at') or '')[:10]} | "
                    f"{r.get('default_branch')} | {(r.get('description') or '')[:100]}"
                    for r in kept[:max_results]
                ],
            }
        )
    except Exception as exc:  # noqa: BLE001
        return fail("GitHub", exc)


@server.tool()
def github_tree(repo: str, path: str = "", ref: str | None = None) -> str:
    """List the files and folders at a path in a repo. repo is "owner/name" or just "name" for the default owner."""
    try:
        data = get(
            f"{API}/repos/{_full(repo)}/contents/{path.strip('/')}",
            {"ref": ref} if ref else None,
            headers=_headers(),
        ).json()
        if isinstance(data, dict):
            data = [data]
        return out(
            [{"path": e["path"], "type": e["type"], "size": e.get("size")} for e in data]
        )
    except Exception as exc:  # noqa: BLE001
        return fail("GitHub", exc)


@server.tool()
def github_read_file(repo: str, path: str, ref: str | None = None, offset: int = 0, max_chars: int = 30000) -> str:
    """Read a text file from a repo at a branch, tag or commit (default branch if ref is omitted)."""
    try:
        text = get(
            f"{API}/repos/{_full(repo)}/contents/{path.strip('/')}",
            {"ref": ref} if ref else None,
            headers=_headers(raw=True),
        ).text
        return out(
            {
                "file": f"{_full(repo)}:{path}@{ref or 'default'}",
                "total_chars": len(text),
                "offset": offset,
                "text": text[offset : offset + max_chars],
                "more": offset + max_chars < len(text),
            },
            limit=max_chars + 2000,
        )
    except Exception as exc:  # noqa: BLE001
        return fail("GitHub", exc)


@server.tool()
def github_branches_and_commits(repo: str, ref: str | None = None, path: str | None = None, max_commits: int = 15) -> str:
    """List a repo's branches and its recent commits (optionally for one branch or one path).

    Use this to see what is merged on the default branch as opposed to work
    in progress elsewhere.
    """
    try:
        full = _full(repo)
        branches = get(f"{API}/repos/{full}/branches", {"per_page": 100}, headers=_headers()).json()
        params = {"per_page": min(max_commits, 100)}
        if ref:
            params["sha"] = ref
        if path:
            params["path"] = path
        commits = get(f"{API}/repos/{full}/commits", params, headers=_headers()).json()
        return out(
            {
                "branches": [b["name"] for b in branches],
                "commits": [
                    {
                        "sha": c["sha"][:10],
                        "date": c["commit"]["author"]["date"][:10],
                        "author": c["commit"]["author"]["name"],
                        "message": c["commit"]["message"].splitlines()[0],
                    }
                    for c in commits
                ],
            }
        )
    except Exception as exc:  # noqa: BLE001
        return fail("GitHub", exc)


@server.tool()
def github_search_code(query: str, repo: str | None = None, max_results: int = 20) -> str:
    """Search code on GitHub, in one repo or across the default owner's repos. Needs GITHUB_TOKEN.

    Searches the default branch only. Returns matching files with the lines
    that matched.
    """
    if not os.environ.get("GITHUB_TOKEN"):
        return not_configured("GitHub code search", ["GITHUB_TOKEN"], _TOKEN_HOW)
    try:
        scope = f"repo:{_full(repo)}" if repo else f"user:{_owner()} is:public"
        h = _headers()
        h["Accept"] = "application/vnd.github.text-match+json"
        data = get(
            f"{API}/search/code", {"q": f"{query} {scope}", "per_page": min(max_results, 50)}, headers=h
        ).json()
        return out(
            {
                "total_hits": data.get("total_count"),
                "note": "GitHub code search covers default branches only and "
                "does not index forks; search the upstream repo instead.",
                "records": [
                    {
                        "file": f"{i['repository']['full_name']}:{i['path']}",
                        "matches": [m.get("fragment") for m in i.get("text_matches", [])][:3],
                    }
                    for i in data.get("items", [])
                ],
            }
        )
    except Exception as exc:  # noqa: BLE001
        return fail("GitHub", exc)


if __name__ == "__main__":
    server.run("stdio")
