# Discount retail POS migration

Rehearse a reporting cutover for a synthetic 12-store UK discount chain. Move historical point-of-sale receipt lines from legacy CSV exports to a warehouse, apply the final insert/update/delete delta, and switch the reporting view only after a finance review.

## What to inspect

| Evidence | What it demonstrates |
|---|---|
| [Analyst mapping workbook](fixtures/pos_mapping.xlsx) | Eight source-to-target rules. Branch and receipt keys, legacy code conversions, return signs, channel defaults and UK trading dates. The loader reads this workbook directly. |
| [Warehouse SQL](sql/warehouse.sql) | Raw staging, versioned sales history, load audit, cutover events and a stable reporting view. |
| [Opening reconciliation](evidence/reconciliation-v1.md) | 960 source and target records compared across 12 stores. |
| [Final reconciliation](evidence/reconciliation-v2.md) | 961 records after two inserts, one update and one deletion. The report includes counts, net units and GBP net value by store. |
| [Blocked reconciliation](evidence/blocked-cutover/reconciliation-v2.md) | One wrong SKU stopped cutover even though all store totals matched. |
| [Rehearsal results](evidence/rehearsal.md) and [audit trail](evidence/audit.json) | Full load, rejected delta, corrected replay, release, rollback and re-release. |
| [Cutover runbook](CUTOVER.md) | Owners, sequence, entry criteria, rollback and sign-off template. |

## Run the free rehearsal

Requires Python 3.11+ and the mapping workbook dependency. The rehearsal uses a temporary SQLite database. It recreates the evidence from committed fixtures without cloud access.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python rehearsal.py --output reports
```

The fixture generator models stores, basket lines, returns, checkout and click-and-collect. It produces separate expected-value files that the reconciliation reads without calling the migration's transformation functions. Both sets come from the synthetic scenario. For a real cutover, request a separately produced finance/POS control extract for the same frozen source boundary. The warehouse stores money in integer pence and renders it in GBP for reviewers.

The loader rejects invalid codes, duplicate receipt lines and delta operations inconsistent with prior state. Successful changes are immutable history rows. The active version is recorded in an append-only control table, so rollback restores the previous reporting version while keeping the evidence. Exact batch replays are accepted without writing duplicate rows. Run the migration with one writer and dedicated tables. A different extract or mapping requires a new batch ID.

## Run on Snowflake when access is available

The optional Snowflake path uses the same mapping and reconciliation code, with raw staging, history, audit and the reporting view in Snowflake. The included evidence was executed against SQLite. The Snowflake path requires an existing authorised account and warehouse and can consume credits. No Snowflake resources were created for this project.

Use an empty dedicated schema and an operator role that can use the warehouse, database and schema and create tables and a view in that schema. Use your approved authentication method. Keep secrets out of the repository.

```sh
python -m pip install -r requirements-snowflake.txt
export SNOWFLAKE_ACCOUNT='<organisation>-<account>'
export SNOWFLAKE_USER='<user>'
export SNOWFLAKE_WAREHOUSE='<warehouse>'
export SNOWFLAKE_DATABASE='<database>'
export SNOWFLAKE_SCHEMA='<dedicated schema>'
export SNOWFLAKE_ROLE='<migration operator role>'
export SNOWFLAKE_AUTHENTICATOR=externalbrowser
```

```sh
python migrate.py --backend snowflake init
python migrate.py --backend snowflake load opening 1 FULL fixtures/full.csv
python migrate.py --backend snowflake reconcile 1 fixtures/owner_full.csv
python migrate.py --backend snowflake promote 1 'Demo finance reviewer' reports/reconciliation-v1.json fixtures/owner_full.csv
python migrate.py --backend snowflake load final 2 DELTA fixtures/delta.csv
python migrate.py --backend snowflake reconcile 2 fixtures/owner_delta.csv
python migrate.py --backend snowflake promote 2 'Demo finance reviewer' reports/reconciliation-v2.json fixtures/owner_delta.csv
python migrate.py --backend snowflake status
```

Use the resulting `SERVING_SALES` view for reporting smoke checks. For local manual operation, omit `--backend snowflake` on all commands. The default local database is `retail.db`.

## Describe it accurately in interviews

“I built and rehearsed a full and incremental POS migration for a simulated 12-store discounter. I translated a mapping workbook into a tested loader, reconciled financial totals and line-level data, and proved that a failed control blocked cutover and rollback restored the prior view. I built a Snowflake execution path and verified the rehearsal locally.”

After an actual Snowflake run, record the warehouse query or run IDs and reconciliation evidence before claiming hands-on execution there. This portfolio exercise gives concrete examples to discuss. The retail data, company, cutover and finance approvals are simulated.
