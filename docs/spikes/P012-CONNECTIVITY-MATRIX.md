# P012 — LAN, Cross-Network Pairing and NAT Feasibility Spike

- **Phase:** P012 | **Date:** 2026-12-24
- **Prototype:** `src/operyn/spikes/p012_pairing_spike.py` (local simulation only; zero external ports opened)

| Scenario | Simulated Result | Real Multi-Device Status |
| --- | --- | --- |
| Same LAN encrypted pairing | `DIRECT_LAN_ENCRYPTED` | Deferred to `P118`–`P124` |
| Cross-network direct overlay | `DIRECT_OVERLAY_ENCRYPTED` | Deferred to `P118`–`P124` |
| Double-NAT with configured relay | `RELAY_FALLBACK_ENCRYPTED` | Relay infrastructure not deployed (deferred) |
| Isolated / unreachable peer | `UNREACHABLE_LOCAL_FALLBACK` | Verified (local execution fallback) |

- **Consent separation:** Team membership alone fails handshake without separate `device_consent=True`.
- **Revocation & shell block:** Revoked peers and arbitrary shell task types rejected deterministically.
- **Rollback:** `git revert <commit>`.
