# Discount retail POS migration

## Run with live retail data at zero cloud spend

The default live source is the [Open Prices API](https://prices.openfoodfacts.org/), a public Open Food Facts project. The capture fetches up to 100 recent GBP grocery-price observations in descending source ID order. Each observation has a store location, date, barcode or category, and listed price. The captured project evidence covers 49 store locations. The prices can have different unit bases, so the report uses their sum only as a reconciliation checksum.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt

# Fetch the current bounded slice from the public API.
python live_prices.py capture reports/live/capture.json
python live_prices.py rehearse reports/live/capture.json

# Replay the exact capture included with the project, without API access.
python live_prices.py rehearse evidence/live/capture.json
```

The live mode lands the captured source fields in `price_raw_stage`, maps them into `price_history`, and records the capture hash, ID range and row count in `price_batch_audit`. The older 75% of the capture by ID form the opening load, and the newer 25% form the delta. This rehearses a cutover with actual captured data and a simulated batch boundary. The bounded page represents a sample, and the live delta demonstrates inserts. Use the POS scenario below to test updates, deletes and return rules.

The live mapping preserves the source observation and store IDs, normalizes the date, chooses the barcode or category by item type, converts decimal GBP to integer pence, preserves the duplicate reference and defaults absent price units to `UNSPECIFIED`. Capture retains only the mapping and control fields. The [live report](evidence/live/reconciliation.md) compares row counts and price checksums by store, plus every mapped field. A release event changes the version visible through `serving_prices`. The rehearsal checks both a replay and rollback.

The source is crowdsourced retail price data. Customer sales, store revenue and POS basket quantities are outside its scope. The published dataset is by Open Prices contributors under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/). The project makes an on-demand API request and records observation dates separately from the capture timestamp.

With an authorised Snowflake warehouse, use the connection variables described below and run `python live_prices.py --backend snowflake rehearse evidence/live/capture.json` in a fresh dedicated schema. Capturing and rehearsing locally uses no cloud spend. The included evidence was generated on SQLite.

## Simulated POS migration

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

After an actual Snowflake run, record the warehouse query or run IDs and reconciliation evidence before claiming hands-on execution there. This portfolio exercise gives concrete examples to discuss. The POS transactions, company, cutover and finance approvals are simulated. The separate live run uses public retail price observations.

## Data source and retrieval

Two data sources are used, and they are kept separate:

- Live retail prices: the public Open Prices API at https://prices.openfoodfacts.org/ (an Open Food Facts project). `live_prices.py capture` fetches up to 100 recent GBP grocery-price observations in descending source ID order at the moment it is run, and records the capture hash, ID range and row count in the batch audit. The captured evidence in `evidence/live/capture.json` can be replayed offline with `python live_prices.py rehearse evidence/live/capture.json`, which reproduces the rehearsal without API access. Observation dates are stored separately from the capture timestamp.
- Simulated POS scenario: the 12-store discount chain under `fixtures/` is synthetic, generated by `make_fixtures.py` to rehearse insert, update, delete and return rules. It is labelled synthetic wherever it is used and is not real trading data.

## Error handling

Live capture rejects an unexpected API page, non-unique or out-of-order observation IDs, non-GBP or store-less observations, prices that cannot be expressed in exact GBP pence, and observations with no item. The POS loader rejects unexpected CSV headers, wrong field counts, invalid codes, duplicate receipt lines and delta operations inconsistent with prior state. Promotion requires a passing reconciliation against the owner control extract, versions promote and roll back one step at a time, and exact batch replays are accepted without writing duplicate rows. Money is stored in integer pence. A blocked-cutover example is included: one wrong SKU stopped promotion even though all store totals matched.

## Error analysis and limitations

- Open Prices data is crowdsourced and the capture is a bounded sample of up to 100 recent GBP observations. Prices can have different unit bases, so their sum is used only as a reconciliation checksum, not as revenue. Customer sales, store revenue and POS basket quantities are outside the source's scope.
- The live rehearsal splits one capture into an opening load and a delta, so the batch boundary is simulated and the live delta demonstrates inserts only. Updates, deletes and return rules are demonstrated on the synthetic POS scenario, whose expected-value files come from the same generator; a real cutover needs a separately produced finance or POS control extract for the same frozen source boundary.
- Evidence was generated on SQLite. The Snowflake path uses the same mapping and reconciliation code but no Snowflake resources were created for this project, so warehouse-specific behaviour is unverified.

## Licence

MIT - see [LICENSE](LICENSE). Open Prices data is published by its contributors under the Open Database License.
