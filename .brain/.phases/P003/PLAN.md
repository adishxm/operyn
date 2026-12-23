# P003 — Forge Prototype Recovery, Reproduction and Reusable-Code Audit
Stage: Product scope and execution governance
Initial state: LOCKED (computed from prerequisites; not implementation evidence)
Prerequisite: P002
Independent review: Standard verification; escalate any material security or scope issue

## Objective
Inventory authorized Forge source, establish safe reproducible startup and assess reuse.

## Implementation steps
1. Read PROJECT.md, REQUIREMENTS.md, ARCHITECTURE.md, SECURITY.md, TESTING.md and the preceding gate's accepted report. Inspect the actual checkout and identify existing/reusable implementation rather than duplicating it.
2. Create a scoped task plan for this phase. Establish interface inputs/outputs, affected modules, owners, and dependency contracts before editing. For a planning or spike phase, produce concrete artifacts and reproducible evidence rather than unrelated product code.
3. Implement the phase-specific work: Inventory authorized Forge source, establish safe reproducible startup and assess reuse. Preserve previous accepted behavior. Use approved tools/dependencies and isolated fixtures. Do not expand authority just to complete an item.
4. Produce: Provenance, license and dependency inventory; reproducible startup evidence or documented unavailable source; reuse decision. Record exact file paths, interface/version changes, new tests, dependencies and any hardware/provider limitations.
5. Execute phase-specific acceptance: Run clean setup/build/smoke where source exists; prove fallback clean-room route if originals inaccessible. Use the actual product entry point where applicable; for planning phases validate the documents and trace requirements. Add positive, negative and regression checks matching all acceptance IDs.
6. Fill TESTS.json with executable argv arrays, expected criteria and timeouts; run the phase controller check. Inspect results and logs, verify semantic assertions, document any real-world verification unavailable, and repair failed implementation/tests without weakening requirements.
7. Save sanitized attempt evidence and, if required, genuine independent review. Commit the verified source plus report to local Git; run finalize against the exact commit. Push only to the verified authorized repository/branch when permission, remote and review allow. Continue to the next eligible phase.

## Required deliverables
- Provenance, license and dependency inventory; reproducible startup evidence or documented unavailable source; reuse decision.
- Updated requirement/contract/decision references that this phase actually affects.
- Executable acceptance checks, input fixtures and safe evidence under the phase report.
- A rollback or recovery note for changes with persistent effects.

## Acceptance criteria (mandatory)
- P003-A1: Deliverables exist, match the objective and are reproducible from documented instructions.
- P003-A2: Run clean setup/build/smoke where source exists; prove fallback clean-room route if originals inaccessible.
- P003-A3: Negative/failure, permission and previous behavior checks relevant to this phase pass; no hidden skipped tests, fabricated evidence or unapproved external impact.
- P003-A4: The exact source revision, test commands, results, report, blockers and required independent decision are recorded.

## Out of scope
Do not start a different phase's implementation unless the approved dependency graph makes it eligible. Do not train a frontier model, bypass provider/site limits, share device compute without explicit owner consent, or force public deployment to complete a gate. Do not commit credentials, private user data or raw browser sessions.

## Blocker handling
Identify the exact missing resource, attempted check, permitted preparation, responsible person and resumption condition. If physical hardware, live accounts, cloud approval or independent review is required, record BLOCKED/REVIEW rather than inventing evidence. Preserve the last valid checkpoint.
