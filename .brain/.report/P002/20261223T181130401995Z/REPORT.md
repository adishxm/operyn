# P002 — Desktop-First Scope, Target Operating Systems and Hardware Baseline | Attempt `20261223T181130401995Z`

- **Automated outcome:** `TEST_PASS`
- **Plan key:** `4eac4fe16ae3fee4b0eb10056c69bf17d65bd975cf53c16d5e467f37a09a6f3f`
- **Manifest file count:** `813` tracked/first-party files (including root `README.md`, `P002` deliverables, tests, and contracts; excluding `.git`, `.brain/.report`, `.brain/.review`, `.brain/.worker`, `.brain/.finalizer`, `.brain/.checkpoints`, `.brain/.phases/*/STATUS.json`, secret patterns, and the ignored scaffold ZIP).
- **Independent review required:** `false` (baseline `ACCEPTANCE.yaml` `review_required: false`; read-only hardware probe with zero PII, hostnames, usernames, serial numbers, or system mutations).
- **Branch / remote:** Local `main` tracking `origin/main` (`https://github.com/adishxm/operyn.git`).

## Scope & Deliverables

- `README.md` — repository root overview for Operyn Elite covering vision, honest current status, key governance/P001/P002 links, directory layout, non-goals, and verification commands.
- `docs/platform/P002-PLATFORM-DECISION-RECORD.md` — Windows 11 64-bit Tier 1 support matrix, CPU-only mandatory fallback posture, explicit confirmation of no mandatory web prototype, real measured Baymax probe vs user-reported specs, unmeasured items, and rollback note.
- `docs/platform/P002-CAPABILITY-AND-REQUIREMENTS-MATRIX.md` — capability matrix across OS tiers and execution modes plus draft minimum/baseline/recommended hardware requirements and owner-reserve rules.
- `docs/platform/P002-HARDWARE-BASELINE.json` — sanitized machine-readable measured snapshot (`2026-12-23`, zero PII) capturing real OS edition, CPU, RAM, disk, RTX 4050/Intel GPU, toolchain, risks, and deferred unmeasured items.
- `.brain/.contracts/P002-PLATFORM-BASELINE.json` — active v1 platform baseline contract (`version: 1.0.0`, extends `P001-PRODUCT-SCOPE`).
- `.brain/.decisions/ADR-0002-P002-PLATFORM-AND-HARDWARE-BASELINE.md` — ADR locking Tier 1 Windows 11 64-bit, Home-edition awareness, CPU-only fallback, live RAM/disk preflight checks, no assumed WSL/Docker, and NVML/`nvidia-smi` VRAM probing.
- `.brain/.worker/P002/P002-W1.md`..`P002-W4.md` and `.brain/.finalizer/P002/INTEGRATION.md` — work-package handoff and integration records matching `TASKS.yaml`.
- `tests/phases/P002/test_p002_platform.py` and `.brain/.phases/P002/TESTS.json` — executable verification suite covering `P002-A1`–`P002-A3` plus full P001 regression suite.

## Real Measured Findings (Baymax — Read-Only Probe `2026-12-23`)

- **OS:** Microsoft Windows 11 **Home Single Language**, Version `10.0.26300`, Build `26300`, 64-bit (`Acer Nitro ANV15-52`).
- **CPU:** `Intel(R) Core(TM) 5 210H`, `8` cores / `12` logical processors, `2200` MHz reported max clock; `HypervisorPresent: True`.
- **RAM:** `16,869,351,424` B (`15.71 GiB` physical / `16,473,976` KB visible); `909,512` KB (~`0.87 GiB`) free snapshot under desktop load.
- **System Disk (`C:`):** `475.42 GiB` total, `30.11 GiB` free (`6.3%`).
- **Discrete GPU:** `NVIDIA GeForce RTX 4050 Laptop GPU`, driver `610.47` (`32.0.16.1047`), `6141 MiB` total VRAM (`5920 MiB` free snapshot), compute capability `8.9` (WMI `AdapterRAM` truncates at 4095 MB).
- **Integrated GPU:** `Intel(R) Graphics`, driver `32.0.101.6874`.
- **Toolchain:** Python `3.10.11`, Node `24.11.0`, Git `2.51.2.windows.1`, Rust `1.96.0`; **WSL not installed**, **Docker not installed**.

## Verification Commands & Redacted Evidence

| Check ID | Argv | CWD | Criteria | Exit Code | Output Evidence |
| --- | --- | --- | --- | --- | --- |
| `p002-platform-and-hardware` | `["python", "tests/phases/P002/test_p002_platform.py"]` | `.` | `P002-A1`, `P002-A2`, `P002-A3` | `0` | stdout 52 B (`sha256:42d1c56c6910f8f84af975bba00a8def107d774097db1144a8f0f1cd3defeb52`), stderr 1174 B (`sha256:ff7b4f7d69a0f9e38c9036e2eeff5b519df427b08d0ab447cee63bbfa5`), log `p002-platform-and-hardware.json` (`sha256:d125cea9f46a141669b209e6ba20856c8bbb325e2ab6ea4dc155a5264ac38855`) |
| `p001-regression-check` | `["python", "tests/phases/P001/test_p001_charter.py"]` | `.` | `P002-A3` | `0` | stdout 52 B (`sha256:52b0420d40c54b302c86bd6fa8f1c95983c3083291c88c060d8bc8c1f77fdf2b`), stderr 1368 B (`sha256:8e96f45ebe720f7dacef9e0dbf9eda4d02ef4996a0aa248e9a0eae464baab837`), log `p001-regression-check.json` (`sha256:110f09fda0b950b58cb7672bcc22bf350d35887add31a871697b49c08de8a9ab`) |

- Direct run counts: P002 `testsRun=11 failures=0 errors=0 skipped=0` (0.903s, `OK`); P001 regression `testsRun=13 failures=0 errors=0 skipped=0`.

## Semantic Acceptance Results

- **P002-A1 (PASS):** Root `README.md` (with all local Markdown links verified) and all 10 P002 deliverable/handoff files exist, are non-empty UTF-8 LF, and cross-reference correctly.
- **P002-A2 (PASS):** Actual host hardware measured read-only and recorded with explicit snapshot caveats and unmeasured deferrals (`sustained_cpu_gpu_thermals`, `max_concurrent_sandboxes`, `local_model_tokens_per_second`, `cross_network_nat_and_5_device_mesh`, `non_windows_os_runtime_verification`). Live sanity check matches Windows OS and logical CPU count. CPU-only fallback and no mandatory web prototype verified across JSON, PDR, matrix, contract, and ADR.
- **P002-A3 (PASS):** Negative/adversarial tests verify rejection of dropping CPU-only support, forcing a mandatory web prototype, removing deferred unmeasured sandbox claims, violating `minimum <= baseline <= recommended`, requiring GPU, injecting PII keys (`hostname`), or referencing unknown phase `P999`. Zero secret-like files, private key blocks, or local `C:\Users\` paths in deliverables. Both `brain.py validate` (`VALID: 156`) and full P001 regression (`13/13`) passed with zero skips.
- **P002-A4 (READY FOR FINALIZE):** Exact attempt evidence, hashes, repair history, and factual report recorded; `FINALIZED.json` will be produced against the exact committed revision.

## Repair History

- **Pre-controller direct run:** 1 test assertion failed because `P002-CAPABILITY-AND-REQUIREMENTS-MATRIX.md` used Markdown bolding (`**YES** (mandatory)`) while `test_p002_platform.py` searched for unbolded `YES (mandatory)`. Updated the test token to match the formatted document; zero requirement weakening. Controller attempt `20261223T181130401995Z` passed cleanly on its first execution.

## Blockers, Risks & Rollback

- **Blockers:** None for P002 acceptance. Real host constraints (`DISK_HEADROOM_LOW`, `FREE_RAM_SNAPSHOT_LOW`, `WINDOWS_HOME_NO_BUILTIN_HYPERV`, `WSL_NOT_INSTALLED`, `DOCKER_NOT_INSTALLED`) are carried honestly into `P008` and `P009`.
- **Rollback / recovery:** Revert the P002 commit(s) via `git revert <commit>`. Zero host/OS modifications or external side effects performed.
