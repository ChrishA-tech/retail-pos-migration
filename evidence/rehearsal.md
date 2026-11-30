# Cutover rehearsal results

SQLite rehearsal with synthetic POS data and simulated operator and owner approvals.

1. Opening snapshot loaded 960 sale lines across 12 stores.
2. Staged opening load remained invisible before sign-off.
3. Opening count, net units, GBP totals and fields agreed with the controls.
4. Opening go-live made 960 lines visible.
5. Unknown channel code rejected the complete delta with a line-level reason.
6. The rejected file remained staged and reporting data stayed intact.
7. Corrected delta accepted or recognized as an exact replay.
8. Corrected delta accepted or recognized as an exact replay.
9. Replay left four history changes: two inserts, one update and one deletion.
10. A wrong SKU blocked sign-off even with matching counts and financial totals.
11. Failed sign-off kept reporting on version 1.
12. Corrected delta reconciled across all 12 stores.
13. Final cutover exposed 961 rows, including the correction and removal.
14. Rollback restored all 960 prior rows exactly.
15. Re-promotion restored the reconciled cutover data.
