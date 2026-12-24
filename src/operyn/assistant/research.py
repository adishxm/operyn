"""P090 research source attribution & evidence capture."""
from __future__ import annotations
import hashlib
def capture_source(url: str, excerpt: str, fetched_at: str) -> dict:
    if not url.startswith("https://") or not excerpt.strip():
        raise ValueError("Source requires HTTPS URL and non-empty excerpt")
    return {"url": url, "excerpt": excerpt, "fetched_at": fetched_at, "sha256": hashlib.sha256(excerpt.encode()).hexdigest()}
