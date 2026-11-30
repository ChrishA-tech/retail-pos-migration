# Live grocery-price cutover reconciliation

Captured 2026-11-30T01:10:41+00:00 from [Open Prices](https://prices.openfoodfacts.org/api/v1/prices?size=100&currency=GBP&order_by=-id).
The source observation dates span 2026-06-11 to 2026-11-22. The opening ID watermark is 348635.

The GBP checksum sums listed prices for migration control. It mixes price bases. Use it for agreement checks only.

| Release | Source observations | Warehouse observations | Store locations | Result |
|---|---:|---:|---:|---|
| Opening | 75 | 75 | 35 | PASS |
| After delta | 100 | 100 | 49 | PASS |

## Final comparison by store location

| Open Prices location ID | Source count | Warehouse count | Source GBP checksum | Warehouse GBP checksum |
|---|---:|---:|---:|---:|
| 1908 | 17 | 17 | £27.98 | £27.98 |
| 2222 | 3 | 3 | £4.77 | £4.77 |
| 3538 | 2 | 2 | £4.00 | £4.00 |
| 5655 | 1 | 1 | £2.35 | £2.35 |
| 6834 | 1 | 1 | £1.60 | £1.60 |
| 6871 | 16 | 16 | £23.42 | £23.42 |
| 6883 | 1 | 1 | £6.99 | £6.99 |
| 6891 | 1 | 1 | £1.75 | £1.75 |
| 6892 | 1 | 1 | £4.00 | £4.00 |
| 6913 | 2 | 2 | £3.94 | £3.94 |
| 7002 | 1 | 1 | £2.25 | £2.25 |
| 7010 | 1 | 1 | £2.07 | £2.07 |
| 7023 | 1 | 1 | £1.60 | £1.60 |
| 7034 | 2 | 2 | £11.50 | £11.50 |
| 7042 | 1 | 1 | £0.79 | £0.79 |
| 7084 | 1 | 1 | £3.50 | £3.50 |
| 7101 | 1 | 1 | £1.75 | £1.75 |
| 7110 | 1 | 1 | £2.50 | £2.50 |
| 7186 | 1 | 1 | £1.99 | £1.99 |
| 7203 | 1 | 1 | £0.49 | £0.49 |
| 7208 | 1 | 1 | £2.75 | £2.75 |
| 7265 | 2 | 2 | £3.28 | £3.28 |
| 7275 | 1 | 1 | £1.00 | £1.00 |
| 7288 | 1 | 1 | £3.49 | £3.49 |
| 7296 | 1 | 1 | £1.97 | £1.97 |
| 7345 | 1 | 1 | £0.39 | £0.39 |
| 7400 | 1 | 1 | £2.50 | £2.50 |
| 7401 | 1 | 1 | £0.89 | £0.89 |
| 7505 | 1 | 1 | £2.95 | £2.95 |
| 7545 | 1 | 1 | £1.80 | £1.80 |
| 7552 | 2 | 2 | £2.24 | £2.24 |
| 7558 | 1 | 1 | £5.75 | £5.75 |
| 7587 | 1 | 1 | £1.95 | £1.95 |
| 7607 | 7 | 7 | £10.29 | £10.29 |
| 7626 | 1 | 1 | £9.99 | £9.99 |
| 7690 | 1 | 1 | £1.35 | £1.35 |
| 7703 | 2 | 2 | £91.35 | £91.35 |
| 7755 | 1 | 1 | £2.09 | £2.09 |
| 7783 | 1 | 1 | £0.49 | £0.49 |
| 7798 | 1 | 1 | £1.00 | £1.00 |
| 7822 | 1 | 1 | £4.50 | £4.50 |
| 7875 | 1 | 1 | £1.35 | £1.35 |
| 7876 | 1 | 1 | £6.20 | £6.20 |
| 7914 | 1 | 1 | £1.99 | £1.99 |
| 7941 | 1 | 1 | £20.99 | £20.99 |
| 7986 | 1 | 1 | £0.99 | £0.99 |
| 8027 | 1 | 1 | £3.79 | £3.79 |
| 8028 | 1 | 1 | £1.34 | £1.34 |
| 8031 | 7 | 7 | £20.01 | £20.01 |

Missing IDs: 0. Unexpected IDs: 0. Field differences: 0.

## Release checks

- Loaded 25 new observations and replayed the batch without duplicating any rows.
- Kept the opening reporting view active while the delta was staged.
- Restored the opening view on rollback and verified the final view after re-promotion.

Approvals in this run are simulated. Data is provided by Open Prices contributors under ODbL.
