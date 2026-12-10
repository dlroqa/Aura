# Engineering rules (binding)

Priority order: correctness → security & privacy → architectural integrity → verified functionality
→ reliability → simplicity → maintainability → responsiveness → resource efficiency → speed.

## Evidence
- Every material decision is backed by upstream source, official docs, a reproducible experiment,
  a build, a test or a measured benchmark. Record it (REFERENCE-VERIFICATION, ADRs, HANDOFF).
- Label claims: **VERIFIED FACT**, **PROPOSED DESIGN**, **ENGINEERING HYPOTHESIS**, **MEASURED RESULT**,
  **UNVERIFIED**, **BLOCKED**, **KNOWN LIMITATION**.
- When unsure: investigate → read code → smallest experiment → run → inspect → document → proceed.
- Missing credentials, hardware or authorisation → report BLOCKED. Never substitute a guess.

## Testing integrity
- Test behaviour, not file existence. Distinguish mock / recorded / synthetic / simulated / emulated / real.
- Never weaken assertions, disable or skip failing tests, suppress errors, or regenerate visual
  baselines to make a pipeline green. Skipped ≠ passed; unavailable tests are NOT RUN or BLOCKED.
- Paid or credentialed live tests need owner authorisation and a cost bound.
- Defects: capture → inspect → reproduce → root cause → smallest fix → regression test → re-run → record.

## CI
- GitHub Actions is authoritative. Pin actions by commit SHA; least-privilege `permissions`;
  lockfiles (`package-lock.json`, `uv.lock`); no secrets to untrusted PRs.
- Never fabricate run IDs, links, logs or artifacts.

## Acceptance gates
PLANNED → IMPLEMENTING → AUTOMATED VALIDATION → ARTIFACT VERIFIED → DEVICE ACCEPTANCE PENDING →
DEVICE ACCEPTED → RELEASED; plus BLOCKED, VALIDATION FAILED, REGRESSION DETECTED, REWORK REQUIRED.
Device acceptance requires real hardware evidence and owner confirmation. Don't begin the next
milestone without owner acceptance or explicit authorisation.

## Prohibited shortcuts
Inventing interfaces/capabilities; fabricated progress, builds, tests, screenshots, benchmarks, run
links or device acceptance; placeholder functionality described as working; mock responses in
production paths; hiding errors/regressions; silently replacing approved technology; over-engineering;
leaking credentials; transmitting standby audio; misrepresenting OS restrictions or Memorilla compatibility.

## Documentation maintenance
Binding at every milestone and part of its completion criteria: README, progress table,
implemented-vs-planned, install steps, CI-sourced screenshots, CI evidence, CHANGELOG,
PROJECT-STATE, traceability, known issues/ADRs, link + format check. Full list: `AGENTS.md` →
*Documentation maintenance*. No docs commits solely to record the preceding docs commit's CI.

## Reporting (end of every substantive cycle)
Milestone & state · implementation & files · validation evidence (commands + exit codes, tested SHA,
workflow run links, passed/failed/skipped/not-run) · rendering artifacts · builds & artifact IDs ·
performance (measured only) · device acceptance procedure & status · blockers/risks · next action.
