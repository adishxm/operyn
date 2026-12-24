"""P061 repository import, authorized Git URL validation & workspace prep."""
from __future__ import annotations
from urllib.parse import urlparse

def validate_repo_source(url: str, authorized_orgs: set[str]) -> dict:
    p = urlparse(url)
    if p.scheme not in {"https"}:
        raise PermissionError(f"Only HTTPS authorized git remotes allowed, got {p.scheme!r}")
    parts = [x for x in p.path.strip("/").split("/") if x]
    if len(parts) < 2:
        raise ValueError(f"Invalid repository URL: {url!r}")
    org = parts[0]
    if org not in authorized_orgs:
        raise PermissionError(f"Organization {org!r} not in authorized allowlist")
    return {"host": p.netloc, "org": org, "repo": parts[1].removesuffix(".git"), "authorized": True}
