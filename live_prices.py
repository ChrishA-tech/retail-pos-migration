"""Capture recent UK-currency grocery observations and rehearse a warehouse cutover."""
import argparse
import hashlib
import json
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.request import Request, urlopen

from migrate import ROOT, connect, digest, insert_rows, now, query, transaction

API_URL = "https://prices.openfoodfacts.org/api/v1/prices?size=100&currency=GBP&order_by=-id"
SOURCE_FIELDS = (
    "id", "location_id", "date", "type", "product_code", "category_tag",
    "price", "price_per", "currency", "duplicate_of",
)
TARGET_FIELDS = (
    "observation_id", "location_id", "observed_on", "item_key",
    "price_pence", "price_basis", "duplicate_of",
)
TARGET = ", ".join(TARGET_FIELDS)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def capture(path):
    request = Request(API_URL, headers={"User-Agent": "RetailPOSMigrationPortfolio/1.0 (read-only demo)"})
    with urlopen(request, timeout=30) as response:
        payload = json.load(response, parse_float=Decimal)
    if payload["page"] != 1 or not 2 <= len(payload["items"]) <= 100:
        raise ValueError("Unexpected API page")
    rows = [{field: row[field] for field in SOURCE_FIELDS} for row in payload["items"]]
    for row in rows:
        row["price"] = str(row["price"])
    ids = [row["id"] for row in rows]
    if ids != sorted(set(ids), reverse=True) or any(row["currency"] != "GBP" for row in rows):
        raise ValueError("API did not return unique GBP observations in descending ID order")
    write_json(path, {"source_url": API_URL, "captured_at": now(), "feed_total": payload["total"],
                      "rows": rows})
    return len(rows)


def transform(row):
    if row["currency"] != "GBP" or type(row["location_id"]) is not int or row["location_id"] < 1:
        raise ValueError(f"Invalid currency or missing store for observation {row['id']}")
    amount = Decimal(row["price"]) * 100
    if not amount.is_finite() or amount < 0 or amount != amount.to_integral_value():
        raise ValueError(f"Price cannot be expressed in exact GBP pence for observation {row['id']}")
    kind = row["type"]
    item = {"PRODUCT": row["product_code"], "CATEGORY": row["category_tag"]}.get(kind)
    if not item:
        raise ValueError(f"Missing item for observation {row['id']}")
    return (row["id"], row["location_id"], date.fromisoformat(row["date"]).isoformat(),
            f"{kind}:{item}", int(amount), row["price_per"] or "UNSPECIFIED", row["duplicate_of"])


def load(db, version, batch, rows, fingerprint):
    if not rows:
        raise ValueError("Batch contains no observations")
    low, high = rows[0]["id"], rows[-1]["id"]
    with transaction(db):
        stored = query(db, "SELECT batch_id, capture_sha256, low_id, high_id, row_count FROM price_batch_audit WHERE version_no = ?", (version,))
        if stored:
            if tuple(stored[0]) != (batch, fingerprint, low, high, len(rows)):
                raise ValueError("This version already belongs to another extract")
            return
        previous = query(db, "SELECT COALESCE(MAX(version_no), 0), COALESCE(MAX(high_id), 0) FROM price_batch_audit")[0]
        if version != previous[0] + 1 or low <= previous[1]:
            raise ValueError("Expected the next version with IDs above the previous watermark")
        mapped = [(version, *transform(row)) for row in rows]
        insert_rows(db, "price_raw_stage", [(batch, row["id"], json.dumps(row, sort_keys=True)) for row in rows])
        insert_rows(db, "price_history", mapped)
        query(db, "INSERT INTO price_batch_audit VALUES (?, ?, ?, ?, ?, ?, ?)",
              (version, batch, fingerprint, low, high, len(rows), now()))


def reconcile(db, version, source, manifest_sha):
    expected = {}
    totals = defaultdict(lambda: [0, Decimal(0)])
    for row in source:
        barcode = row["product_code"]
        key = f"PRODUCT:{barcode}" if row["type"] == "PRODUCT" else f"CATEGORY:{row['category_tag']}"
        gbp = Decimal(row["price"])
        totals[row["location_id"]][0] += 1
        totals[row["location_id"]][1] += gbp
        expected[row["id"]] = (row["id"], row["location_id"], row["date"], key,
                               gbp, row["price_per"] or "UNSPECIFIED", row["duplicate_of"])
    actual = {}
    actual_totals = defaultdict(lambda: [0, Decimal(0)])
    for row in query(db, f"SELECT {TARGET} FROM price_history WHERE version_no <= ?", (version,)):
        gbp = Decimal(row[4]) / 100
        actual[row[0]] = (*row[:4], gbp, *row[5:])
        actual_totals[row[1]][0] += 1
        actual_totals[row[1]][1] += gbp
    missing, extra = sorted(expected.keys() - actual.keys()), sorted(actual.keys() - expected.keys())
    fields = [
        {"id": key, "field": "price_gbp" if field == "price_pence" else field,
         "source": str(left), "target": str(right)}
        for key in sorted(expected.keys() & actual.keys())
        for field, left, right in zip(TARGET_FIELDS, expected[key], actual[key], strict=True)
        if left != right
    ]
    stores = [{"location_id": store, "source_count": totals[store][0],
               "target_count": actual_totals[store][0],
               "source_gbp_checksum": f"{totals[store][1]:.2f}",
               "target_gbp_checksum": f"{actual_totals[store][1]:.2f}"}
              for store in sorted(totals.keys() | actual_totals.keys())]
    return {"version": version, "capture_sha256": manifest_sha, "source_count": len(expected),
            "target_count": len(actual), "stores": stores, "missing": missing, "extra": extra,
            "field_differences": fields,
            "status": "PASS" if expected and not (missing or extra or fields) else "FAIL"}


def release(db, version, action, report=None):
    with transaction(db):
        previous = query(db, "SELECT event_no, active_version FROM price_release ORDER BY event_no DESC LIMIT 1")
        event, active = previous[0] if previous else (0, 0)
        if action == "PROMOTE":
            if version != active + 1 or report is None or report["version"] != version or report["status"] != "PASS":
                raise ValueError("Promotion requires a passing reconciliation for the next version")
            actor = "Simulated retail data reviewer"
            fingerprint = hashlib.sha256(json.dumps(report, sort_keys=True).encode()).hexdigest()
        else:
            if version != active - 1:
                raise ValueError("Rollback requires the previous version")
            actor, fingerprint = "Simulated cutover lead", None
        query(db, "INSERT INTO price_release VALUES (?, ?, ?, ?, ?, ?)",
              (event + 1, version, action, actor, fingerprint, now()))


def render(manifest, full, delta, pivot, checks):
    lines = ["# Live grocery-price cutover reconciliation", "",
             f"Captured {manifest['captured_at']} from [Open Prices]({manifest['source_url']}).",
             f"The source observation dates span {min(row['date'] for row in manifest['rows'])} to "
             f"{max(row['date'] for row in manifest['rows'])}. The opening ID watermark is {pivot}.", "",
             "The GBP checksum sums listed prices for migration control. It mixes price bases. "
             "Use it for agreement checks only.", "",
             "| Release | Source observations | Warehouse observations | Store locations | Result |",
             "|---|---:|---:|---:|---|"]
    for label, report in (("Opening", full), ("After delta", delta)):
        lines.append(f"| {label} | {report['source_count']} | {report['target_count']} | "
                     f"{len(report['stores'])} | {report['status']} |")
    lines += ["", "## Final comparison by store location", "",
              "| Open Prices location ID | Source count | Warehouse count | Source GBP checksum | Warehouse GBP checksum |",
              "|---|---:|---:|---:|---:|"]
    for row in delta["stores"]:
        lines.append(f"| {row['location_id']} | {row['source_count']} | {row['target_count']} | "
                     f"£{row['source_gbp_checksum']} | £{row['target_gbp_checksum']} |")
    lines += ["", f"Missing IDs: {len(delta['missing'])}. Unexpected IDs: {len(delta['extra'])}. "
              f"Field differences: {len(delta['field_differences'])}.", "",
              "## Release checks", "", *[f"- {check}" for check in checks], "",
              "Approvals in this run are simulated. Data is provided by Open Prices contributors under ODbL."]
    return "\n".join(lines) + "\n"


def rehearse(db, captured, output):
    manifest = json.loads(captured.read_text(encoding="utf-8"))
    rows = sorted(manifest["rows"], key=lambda row: row["id"])
    if len(rows) < 2 or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("Capture must contain at least two distinct observations")
    fingerprint = digest(captured)
    split = len(rows) * 3 // 4
    opening, changes = rows[:split], rows[split:]
    for statement in (ROOT / "sql/live_prices.sql").read_text().split(";"):
        if statement.strip():
            query(db, statement)
    if query(db, "SELECT COUNT(*) FROM price_batch_audit")[0][0]:
        raise ValueError("Use an empty warehouse schema or a fresh SQLite database for a new rehearsal")
    serving = f"SELECT {TARGET} FROM serving_prices ORDER BY observation_id"
    load(db, 1, "OPENING", opening, fingerprint)
    first = reconcile(db, 1, opening, fingerprint)
    release(db, 1, "PROMOTE", first)
    baseline = query(db, serving)
    load(db, 2, "DELTA", changes, fingerprint)
    load(db, 2, "DELTA", changes, fingerprint)
    if len(baseline) != len(opening) or query(db, serving) != baseline:
        raise AssertionError("The delta changed reporting before promotion")
    final = reconcile(db, 2, rows, fingerprint)
    release(db, 2, "PROMOTE", final)
    published = query(db, serving)
    if len(published) != len(rows):
        raise AssertionError("Release count differs from the captured feed")
    release(db, 1, "ROLLBACK")
    if query(db, serving) != baseline:
        raise AssertionError("Rollback did not restore the opening view")
    release(db, 2, "PROMOTE", final)
    if query(db, serving) != published:
        raise AssertionError("Re-promotion did not restore the reconciled view")
    write_json(output / "reconciliation.json", {"opening": first, "final": final})
    write_json(output / "audit.json", {
        "batches": query(db, """SELECT version_no, batch_id, capture_sha256, low_id, high_id, row_count, recorded_at
            FROM price_batch_audit ORDER BY version_no"""),
        "releases": query(db, "SELECT * FROM price_release ORDER BY event_no"),
    })
    (output / "reconciliation.md").write_text(render(manifest, first, final, opening[-1]["id"], [
        f"Loaded {len(changes)} new observations and replayed the batch without duplicating any rows.",
        "Kept the opening reporting view active while the delta was staged.",
        "Restored the opening view on rollback and verified the final view after re-promotion.",
    ]), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("sqlite", "snowflake"), default="sqlite")
    parser.add_argument("--db", default=":memory:")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("capture", "rehearse"):
        sub = commands.add_parser(command)
        sub.add_argument("capture_file", type=Path)
        if command == "rehearse":
            sub.add_argument("--output", type=Path, default=Path("reports/live"))
    args = parser.parse_args()
    if args.command == "capture":
        print(f"Captured {capture(args.capture_file)} live observations.")
        return
    db = connect(args)
    try:
        rehearse(db, args.capture_file, args.output)
    finally:
        db.close()
    print(f"Passed live-price cutover rehearsal. Reports saved to {args.output}.")


if __name__ == "__main__":
    main()
