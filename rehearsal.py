"""Exercise the complete migration and write reviewable evidence."""
import argparse
import csv
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory

from migrate import ROOT, candidate, initialize, load, publish_reports, query, reconcile, state, switch


def rehearse(db, output, scratch):
    data = ROOT / "fixtures"
    workbook = data / "pos_mapping.xlsx"
    owner_full, owner_delta = data / "owner_full.csv", data / "owner_delta.csv"
    checks = []

    def check(condition, description):
        if not condition:
            raise AssertionError(description)
        checks.append(description)

    def serving():
        return query(db, "SELECT * FROM serving_sales ORDER BY sale_key")

    initialize(db)
    check(load(db, "opening", 1, "FULL", data / "full.csv", workbook)[0] == "LOADED",
          "Opening snapshot loaded 960 sale lines across 12 stores.")
    check(serving() == [], "Staged opening load remained invisible before sign-off.")
    full = reconcile(db, 1, owner_full)
    check(full["status"] == "PASS" and len(full["stores"]) == 12 and len(candidate(db, 1)) == 960,
          "Opening count, net units, GBP totals and fields agreed with the controls.")
    full_report = publish_reports(full, output)
    switch(db, "PROMOTE", 1, "Demo finance owner", full_report, owner_full)
    baseline = serving()
    check(len(baseline) == 960, "Opening go-live made 960 lines visible.")

    rejected = load(db, "final-invalid", 2, "DELTA", data / "delta_rejected.csv", workbook)
    check(rejected[0] == "REJECTED" and len(rejected[1]) == 1,
          "Unknown channel code rejected the complete delta with a line-level reason.")
    check(query(db, "SELECT COUNT(*) FROM raw_stage WHERE batch_id = 'final-invalid'")[0][0] == 4
          and serving() == baseline and candidate(db, 2) == candidate(db, 1),
          "The rejected file remained staged and reporting data stayed intact.")
    for _ in range(2):
        check(load(db, "final", 2, "DELTA", data / "delta.csv", workbook) == ("LOADED", []),
              "Corrected delta accepted or recognized as an exact replay.")
    check(query(db, "SELECT COUNT(*) FROM sale_history WHERE version_no = 2")[0][0] == 4,
          "Replay left four history changes: two inserts, one update and one deletion.")

    mismatch = scratch / "owner_mismatch.csv"
    with owner_delta.open(newline="", encoding="utf-8") as source:
        reader = csv.reader(source)
        header, *rows = reader
    rows[0][header.index("sku")] = "SKU-CHECK"
    with mismatch.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)
    failed = reconcile(db, 2, mismatch)
    failed_report = publish_reports(failed, output / "blocked-cutover")
    check(failed["status"] == "FAIL" and len(failed["field_differences"]) == 1
          and all(row["expected"] == row["target"] for row in failed["stores"]),
          "A wrong SKU blocked sign-off even with matching counts and financial totals.")
    try:
        switch(db, "PROMOTE", 2, "Demo finance owner", failed_report, mismatch)
    except ValueError:
        check(state(db)[1] == 1 and serving() == baseline, "Failed sign-off kept reporting on version 1.")
    else:
        raise AssertionError("Failed reconciliation was allowed through")

    delta = reconcile(db, 2, owner_delta)
    check(delta["status"] == "PASS", "Corrected delta reconciled across all 12 stores.")
    final_report = publish_reports(delta, output)
    switch(db, "PROMOTE", 2, "Demo finance owner", final_report, owner_delta)
    final = serving()
    check(len(final) == 961 and any(row[0] == "UK001-1000-1" and row[6] == 600 for row in final)
          and not any(row[0] == "UK002-1001-1" for row in final),
          "Final cutover exposed 961 rows, including the correction and removal.")
    switch(db, "ROLLBACK", 1, "Demo cutover lead")
    check(serving() == baseline, "Rollback restored all 960 prior rows exactly.")
    switch(db, "PROMOTE", 2, "Demo finance owner", final_report, owner_delta)
    check(serving() == final, "Re-promotion restored the reconciled cutover data.")

    audit = {
        "batches": query(db, "SELECT * FROM batch_audit ORDER BY version_no, batch_id"),
        "batch_columns": ["batch_id", "version", "mode", "source_sha256", "mapping_sha256",
                          "source_rows", "accepted_rows", "reject_detail", "outcome", "recorded_at"],
        "control_events": query(db, "SELECT * FROM control_event ORDER BY event_no"),
        "event_columns": ["sequence", "active_version", "action", "actor", "report_sha256", "recorded_at"],
    }
    (output / "audit.json").write_text(json.dumps(audit, indent=2, default=str) + "\n", encoding="utf-8")
    (output / "rehearsal.md").write_text(
        "# Cutover rehearsal results\n\n"
        "SQLite rehearsal with synthetic POS data and simulated operator and owner approvals.\n\n"
        + "\n".join(f"{number}. {description}" for number, description in enumerate(checks, 1)) + "\n",
        encoding="utf-8")
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("reports"))
    args = parser.parse_args()
    with TemporaryDirectory() as directory, sqlite3.connect(":memory:", isolation_level=None) as db:
        checks = rehearse(db, args.output, Path(directory))
    print(f"{len(checks)} checks passed. Reports written to {args.output}")


if __name__ == "__main__":
    main()
