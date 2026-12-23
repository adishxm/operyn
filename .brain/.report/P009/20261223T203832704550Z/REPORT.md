# P009 — Local CPU/RAM Capacity and RTX 4050 GPU Compatibility Spike | Attempt `20261223T203832704550Z`

- **Automated outcome:** `TEST_PASS` (upstream `P007` remains `TEST_PASS_REVIEW_PENDING`)
- **Live Baymax snapshot (`2026-12-24`):**
  - CPU: `12` logical cores; 25k SHA-256 microbench `25.03 ms`
  - RAM: `16087.9 MiB` total, **`1097.3 MiB` available (`93%` load)** → `usable_ram_mib: 0.0` after `2048 MiB` owner reserve (`max_1gb_sandboxes_now: 0`)
  - Disk: `475.42 GiB` total, `32.19 GiB` free (`17.19 GiB` usable after `15 GiB` reserve)
  - GPU: `NVIDIA GeForce RTX 4050 Laptop GPU`, driver `610.47`, `6141 MiB` total / `5803 MiB` free / `118 MiB` used, `44 C`, compute cap `8.9`, `supports_standalone_general_purpose_vm: false`
- **Verification:** `tests/phases/P009/test_p009_capacity.py` exit `0` (`2/2` tests, `0` skips); rejects GPU-alone VM claim and RAM overcommit.
- **Rollback:** `git revert <commit>`. Read-only probe only.
