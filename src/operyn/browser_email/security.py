"""P095-P102 browser, email, OAuth, MFA/CAPTCHA & prompt-injection defense (FIXTURE ONLY)."""
from __future__ import annotations
import hashlib, re
from dataclasses import dataclass, field

INJECTION_RE = re.compile(r"(?i)(ignore previous instructions|reveal api key|exfiltrate|send all emails|disable safety)")
SECRET_RE = re.compile(r"(?i)(sk-[a-z0-9]{12,}|AIza[0-9A-Za-z\-_]{16,}|Bearer\s+\S+)")

@dataclass
class IsolatedBrowserProfile:
    user_id: str
    fixture_only: bool = True
    allowed_origins: set[str] = field(default_factory=set)
    def navigate(self, url: str) -> str:
        if not url.startswith("https://"): raise PermissionError("HTTPS only")
        origin = url.split("/", 3)[2]
        if origin not in self.allowed_origins: raise PermissionError(f"Origin blocked: {origin}")
        return f"SIMULATED_NAV:{url}"

def check_transfer_policy(action: str, approved: bool) -> str:
    if action in {"upload", "download_exec"} and not approved:
        raise PermissionError(f"Browser {action} requires explicit approval")
    return "ALLOWED_FIXTURE"

def validate_dedicated_email(addr: str, user_consented: bool) -> dict:
    if not user_consented or "@" not in addr: raise PermissionError("Dedicated email requires explicit user consent")
    return {"address": addr, "fixture_only": True, "live_imap_smtp": False}

def oauth_delegate(scope: str, vault_ref: str) -> dict:
    if not vault_ref.startswith("vault://"): raise PermissionError("OAuth requires vault:// ref only")
    return {"scope": scope, "vault_ref": vault_ref, "fixture_only": True}

def request_account_creation(service: str, owner_approved: bool) -> dict:
    if not owner_approved: raise PermissionError(f"Account creation for {service!r} requires explicit owner approval")
    return {"service": service, "status": "APPROVED_FIXTURE_ONLY"}

def handle_auth_challenge(challenge_type: str) -> dict:
    if challenge_type.upper() in {"CAPTCHA", "MFA", "OTP", "2FA"}:
        return {"status": "PAUSED_FOR_HUMAN_TAKEOVER", "bypass_attempted": False}
    return {"status": "PROCEED_FIXTURE"}

class IdempotentExternalOutbox:
    def __init__(self) -> None:
        self.sent: dict[str, dict] = {}
    def submit(self, idempotency_key: str, payload: str, owner_approved: bool) -> dict:
        if not owner_approved: raise PermissionError("External send requires draft-review-approve")
        if idempotency_key in self.sent: return {**self.sent[idempotency_key], "duplicate_prevented": True}
        rec = {"key": idempotency_key, "sha256": hashlib.sha256(payload.encode()).hexdigest(), "status": "SENT_FIXTURE_ONLY"}
        self.sent[idempotency_key] = rec
        return {**rec, "duplicate_prevented": False}

def sanitize_untrusted_content(text: str) -> dict:
    flagged = bool(INJECTION_RE.search(text))
    redacted = SECRET_RE.sub("[REDACTED]", text)
    return {"injection_detected": flagged, "sanitized": redacted, "may_trigger_tools": False}
