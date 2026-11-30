# Retail cutover reconciliation for version 2

**Control result: FAIL**

Compare the source-owner extract with the candidate reporting data. Returns are negative.
Approval is recorded separately after review.

| Store | Expected rows | Target rows | Expected units | Target units | Expected net | Target net |
|---|---:|---:|---:|---:|---:|---:|
| UK001 | 80 | 80 | 106 | 106 | £146.95 | £146.95 |
| UK002 | 79 | 79 | 103 | 103 | £140.94 | £140.94 |
| UK003 | 80 | 80 | 104 | 104 | £142.31 | £142.31 |
| UK004 | 80 | 80 | 104 | 104 | £142.31 | £142.31 |
| UK005 | 80 | 80 | 104 | 104 | £142.31 | £142.31 |
| UK006 | 80 | 80 | 104 | 104 | £142.31 | £142.31 |
| UK007 | 80 | 80 | 104 | 104 | £142.31 | £142.31 |
| UK008 | 81 | 81 | 106 | 106 | £150.29 | £150.29 |
| UK009 | 80 | 80 | 104 | 104 | £142.31 | £142.31 |
| UK010 | 80 | 80 | 104 | 104 | £142.31 | £142.31 |
| UK011 | 80 | 80 | 104 | 104 | £142.31 | £142.31 |
| UK012 | 81 | 81 | 103 | 103 | £138.32 | £138.32 |
| **All stores** | 961 | 961 | 1250 | 1250 | £1,714.98 | £1,714.98 |

- Missing keys: 0
- Unexpected keys: 0
- Field mismatches: 1

| Sale line | Field | Expected | Target |
|---|---|---|---|
| UK001-1000-1 | sku | SKU-CHECK | SKU-012 |

See the companion JSON for all exceptions and the owner-extract fingerprint.
