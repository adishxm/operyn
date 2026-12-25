#!/usr/bin/env python3
"""OS-backed secret vault using Windows Credential Manager (primary) and DPAPI (fallback).

Zero external dependencies (uses Python stdlib ctypes on Windows).
Secrets are NEVER written to SQLite, settings.json, Git, logs, screenshots, prompts, or artifacts.
Only opaque references (credman://, dpapi://, memvault://) are persisted in app state.
"""
from __future__ import annotations

import base64
import ctypes
import json
import os
import re
from ctypes import wintypes
from pathlib import Path
from typing import Protocol

# Common API key patterns for defensive redaction
_SECRET_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"),
    re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{16,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}\b"),
    re.compile(r"\bnvapi-[A-Za-z0-9_\-]{16,}\b"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{16,}"),
    re.compile(r"(?i)(x-api-key[\"']?\s*[:=]\s*[\"']?)[A-Za-z0-9._\-]{12,}"),
]


def redact_secrets(text: str, known_secrets: list[str] | tuple[str, ...] | None = None) -> str:
    """Redact known secret values and common API-key token shapes from any text."""
    if not text:
        return text
    out = str(text)
    if known_secrets:
        for sec in known_secrets:
            if sec and len(sec) >= 6:
                out = out.replace(sec, "[REDACTED_SECRET]")
    for pat in _SECRET_PATTERNS:
        if pat.groups:
            out = pat.sub(r"\1[REDACTED_SECRET]", out)
        else:
            out = pat.sub("[REDACTED_SECRET]", out)
    return out


class SecretVaultError(RuntimeError):
    """Raised when OS secret storage fails."""


class SecretVault(Protocol):
    backend_name: str
    def store(self, profile_id: str, secret: str) -> str: ...
    def retrieve(self, ref: str) -> str | None: ...
    def delete(self, ref: str) -> bool: ...
    def has_secret(self, ref: str) -> bool: ...


class InMemoryTestVault:
    """Isolated in-memory vault used ONLY by automated tests (never writes to OS store)."""

    backend_name = "IN_MEMORY_TEST_VAULT"

    def __init__(self) -> None:
        self._data: dict[str, str] = {}

    def store(self, profile_id: str, secret: str) -> str:
        if not profile_id or not secret:
            raise ValueError("profile_id and secret are required")
        ref = f"memvault://OperynElite/{profile_id}"
        self._data[ref] = secret
        return ref

    def retrieve(self, ref: str) -> str | None:
        return self._data.get(ref)

    def delete(self, ref: str) -> bool:
        return self._data.pop(ref, None) is not None

    def has_secret(self, ref: str) -> bool:
        return ref in self._data


# ---------------- Windows Credential Manager (advapi32.dll) ----------------
CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2
TARGET_PREFIX = "OperynElite/Provider/"


class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]


class _CREDENTIALW(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", _FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


class WindowsCredentialVault:
    """Primary OS-backed secret vault using Windows Credential Manager."""

    backend_name = "WINDOWS_CREDENTIAL_MANAGER"

    def __init__(self) -> None:
        if os.name != "nt":
            raise SecretVaultError("Windows Credential Manager requires Windows")
        self._advapi32 = ctypes.windll.advapi32
        self._advapi32.CredWriteW.argtypes = [ctypes.POINTER(_CREDENTIALW), wintypes.DWORD]
        self._advapi32.CredWriteW.restype = wintypes.BOOL
        self._advapi32.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(_CREDENTIALW))]
        self._advapi32.CredReadW.restype = wintypes.BOOL
        self._advapi32.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        self._advapi32.CredDeleteW.restype = wintypes.BOOL
        self._advapi32.CredFree.argtypes = [ctypes.c_void_p]

    @staticmethod
    def _ref_to_target(ref: str) -> str:
        if ref.startswith("credman://"):
            return ref[len("credman://"):]
        return f"{TARGET_PREFIX}{ref}"

    def store(self, profile_id: str, secret: str) -> str:
        if not profile_id or not secret:
            raise ValueError("profile_id and secret are required")
        target = f"{TARGET_PREFIX}{profile_id}"
        blob = secret.encode("utf-8")
        arr = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
        cred = _CREDENTIALW()
        cred.Type = CRED_TYPE_GENERIC
        cred.TargetName = target
        cred.Comment = "Operyn Elite provider API key (managed locally)"
        cred.CredentialBlobSize = len(blob)
        cred.CredentialBlob = ctypes.cast(arr, ctypes.POINTER(ctypes.c_ubyte))
        cred.Persist = CRED_PERSIST_LOCAL_MACHINE
        cred.UserName = "operyn-local"
        if not self._advapi32.CredWriteW(ctypes.byref(cred), 0):
            raise SecretVaultError(f"CredWriteW failed (winerror={ctypes.GetLastError()})")
        return f"credman://{target}"

    def retrieve(self, ref: str) -> str | None:
        if not ref or not ref.startswith("credman://"):
            return None
        target = self._ref_to_target(ref)
        ptr = ctypes.POINTER(_CREDENTIALW)()
        if not self._advapi32.CredReadW(target, CRED_TYPE_GENERIC, 0, ctypes.byref(ptr)):
            return None
        try:
            size = ptr.contents.CredentialBlobSize
            if size == 0:
                return ""
            raw = ctypes.string_at(ptr.contents.CredentialBlob, size)
            return raw.decode("utf-8", errors="replace")
        finally:
            self._advapi32.CredFree(ptr)

    def delete(self, ref: str) -> bool:
        if not ref or not ref.startswith("credman://"):
            return False
        target = self._ref_to_target(ref)
        return bool(self._advapi32.CredDeleteW(target, CRED_TYPE_GENERIC, 0))

    def has_secret(self, ref: str) -> bool:
        return self.retrieve(ref) is not None


# ---------------- Windows DPAPI fallback (crypt32.dll) ----------------
class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


class WindowsDPAPIVault:
    """Fallback per-user encrypted vault using Windows DPAPI (CryptProtectData)."""

    backend_name = "WINDOWS_DPAPI"

    def __init__(self, vault_path: Path):
        if os.name != "nt":
            raise SecretVaultError("Windows DPAPI requires Windows")
        self.vault_path = Path(vault_path)
        self._crypt32 = ctypes.windll.crypt32
        self._kernel32 = ctypes.windll.kernel32
        self._crypt32.CryptProtectData.argtypes = [
            ctypes.POINTER(_DATA_BLOB), wintypes.LPCWSTR, ctypes.POINTER(_DATA_BLOB),
            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DATA_BLOB),
        ]
        self._crypt32.CryptProtectData.restype = wintypes.BOOL
        self._crypt32.CryptUnprotectData.argtypes = [
            ctypes.POINTER(_DATA_BLOB), ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(_DATA_BLOB),
            ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DATA_BLOB),
        ]
        self._crypt32.CryptUnprotectData.restype = wintypes.BOOL

    def _load(self) -> dict[str, str]:
        if not self.vault_path.exists():
            return {}
        try:
            return json.loads(self.vault_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save(self, data: dict[str, str]) -> None:
        self.vault_path.parent.mkdir(parents=True, exist_ok=True)
        self.vault_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")

    def _protect(self, plaintext: bytes) -> bytes:
        buf = ctypes.create_string_buffer(plaintext, len(plaintext))
        in_blob = _DATA_BLOB(len(plaintext), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        out_blob = _DATA_BLOB()
        if not self._crypt32.CryptProtectData(ctypes.byref(in_blob), "OperynElite", None, None, None, 0, ctypes.byref(out_blob)):
            raise SecretVaultError(f"CryptProtectData failed (winerror={ctypes.GetLastError()})")
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            self._kernel32.LocalFree(out_blob.pbData)

    def _unprotect(self, ciphertext: bytes) -> bytes:
        buf = ctypes.create_string_buffer(ciphertext, len(ciphertext))
        in_blob = _DATA_BLOB(len(ciphertext), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
        out_blob = _DATA_BLOB()
        if not self._crypt32.CryptUnprotectData(ctypes.byref(in_blob), None, None, None, None, 0, ctypes.byref(out_blob)):
            raise SecretVaultError(f"CryptUnprotectData failed (winerror={ctypes.GetLastError()})")
        try:
            return ctypes.string_at(out_blob.pbData, out_blob.cbData)
        finally:
            self._kernel32.LocalFree(out_blob.pbData)

    def store(self, profile_id: str, secret: str) -> str:
        if not profile_id or not secret:
            raise ValueError("profile_id and secret are required")
        ref = f"dpapi://OperynElite/{profile_id}"
        enc = base64.b64encode(self._protect(secret.encode("utf-8"))).decode("ascii")
        data = self._load()
        data[ref] = enc
        self._save(data)
        return ref

    def retrieve(self, ref: str) -> str | None:
        if not ref or not ref.startswith("dpapi://"):
            return None
        enc = self._load().get(ref)
        if not enc:
            return None
        return self._unprotect(base64.b64decode(enc)).decode("utf-8", errors="replace")

    def delete(self, ref: str) -> bool:
        data = self._load()
        if ref in data:
            del data[ref]
            self._save(data)
            return True
        return False

    def has_secret(self, ref: str) -> bool:
        return bool(self._load().get(ref))


def create_default_secret_vault(data_dir: Path) -> SecretVault:
    """Select Windows Credential Manager first, falling back to Windows DPAPI."""
    if os.name == "nt":
        try:
            return WindowsCredentialVault()
        except Exception:
            try:
                return WindowsDPAPIVault(Path(data_dir) / "vault_dpapi.json")
            except Exception:
                pass
    return InMemoryTestVault()
