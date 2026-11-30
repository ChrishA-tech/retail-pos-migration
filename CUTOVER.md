# POS reporting cutover runbook

**Scope** is reporting on receipt lines across 12 stores. Checkout and payment processing stay in the POS. Data includes sales, returns and click-and-collect. The migration has a single writer. The simulated reporting contract is the `serving_sales` view.

| Owner | Responsibility |
|---|---|
| POS extract owner | Produce a complete opening snapshot and a final delta bounded by the two recorded source export markers. Confirm files are closed and complete and retain the original exports. |
| Migration operator | Check filenames, row counts, fingerprints and mapping version. Load the batch, investigate rejects and prepare reconciliation. |
| Retail finance reviewer | Confirm all stores are present. Verify record counts, net units, net sales and field exceptions against the independent owner extract. |
| Cutover lead | Set the reporting change window, record the decision, authorise the view switch and own rollback communications. |

## Opening load and final change window

1. Agree the reporting freeze window with store operations and finance. Record the opening export marker, final cutoff and expected store coverage. Validate source totals using the same GBP net-sales and returns definitions.
2. Import the full snapshot as version 1. Compare it with the opening controls. In the rehearsal, publish version 1 as the baseline to exercise fallback.
3. Freeze the legacy reporting extract at the final cutoff. Export and retain the final delta between the two markers, including deletions. In this fixture the opening and delta files stand in for pre-bounded POS exports.
4. Load version 2. A rejected batch is a no-go. Investigate the raw staged rows and the batch-audit reason. Obtain a corrected authoritative export, use a new batch ID and keep version 1 active during the correction.
5. Reconcile version 2 against the finance owner's final control extract. Require all 12 stores, exact row, unit and penny totals and zero missing, extra or mismatched fields. Confirm the finance owner has reviewed the report and record their approval reference.
6. Promote version 2 with the approved reconciliation JSON and matching owner extract. The application recomputes the checks before publishing and records the report digest and supplied actor. In a real deployment, restrict publishing privileges and retain authenticated approval in the change ticket.
7. Smoke-check the reporting connection and store totals, including a known return, the corrected line and the deleted line. Confirm the next refresh is visible to finance. Keep the legacy reporting fallback available through the agreed support window.

## Rollback

Trigger rollback if reporting fails, the cutover misses the agreed window or finance identifies a discrepancy that cannot be resolved within the window. Use `python migrate.py rollback 1 "Cutover lead"` with the same database options as promotion. Finance verifies version 1 totals and the cutover lead communicates the rollback. Preserve staging, history and audit evidence. Resolve the issue and obtain fresh approval before another promotion.

## Business sign-off record

| Field | Entry |
|---|---|
| Cutover ticket and window | |
| Opening export marker and final cutoff | |
| Candidate version and batch ID | |
| Report name and SHA-256 | |
| Record counts and net-sales totals checked by store | |
| Exceptions and resolution | |
| Finance reviewer and timestamp | |
| Go or no-go decision | |
| Cutover lead and post-release validation time | |
