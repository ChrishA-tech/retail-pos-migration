"""Run a controlled POS migration on SQLite or Snowflake."""
import argparse
import csv
import hashlib
import json
import os
import re
import sqlite3
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).parent
FIELDS = ("sale_key", "store_id", "sale_date", "sku", "movement", "units", "net_pence", "channel")
PROJECTION = ", ".join(FIELDS)
SOURCE = {"store", "receipt", "line", "trading_day", "item", "type_code", "qty", "net_minor", "channel_code", "change"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_csv(path, fields):
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or len(reader.fieldnames) != len(fields) or set(reader.fieldnames) != set(fields):
            raise ValueError(f"Unexpected CSV headers in {path.name}")
        rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError(f"Wrong field count in {path.name}")
    return rows


def read_mapping(path):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = list(book["POS mapping"].values)
    finally:
        book.close()
    expected_rules = {"sale_key": "key", "store_id": "store", "sale_date": "date",
                      "sku": "sku", "movement": "movement", "units": "signed",
                      "net_pence": "signed", "channel": "channel"}
    result = {}
    if not rows or rows[0][:4] != ("target", "source", "rule", "default"):
        raise ValueError("Unexpected mapping workbook headers")
    for target, source, rule, default, _ in rows[1:]:
        if target in result or expected_rules.get(target) != rule:
            raise ValueError(f"Unsupported or duplicate mapping for {target}")
        if not isinstance(source, str) or not set(source.split("+")) <= SOURCE:
            raise ValueError(f"Unknown source column for {target}")
        result[target] = (source, rule, default)
    if set(result) != set(FIELDS):
        raise ValueError("Mapping must cover every target field")
    return result


def unsigned(value):
    if not re.fullmatch(r"[0-9]{1,12}", value):
        raise ValueError(f"Expected an unsigned integer, got {value!r}")
    return int(value)


def store_code(value):
    store = unsigned(value)
    if not 1 <= store <= 999:
        raise ValueError("Store number outside 1–999")
    return f"UK{store:03}"


def convert(row, mapping, change):
    key_source = mapping["sale_key"][0].split("+")
    if len(key_source) != 3:
        raise ValueError("Sale key needs store, receipt and line")
    branch, receipt, line = (row[column].strip() for column in key_source)
    key = f"{store_code(branch)}-{unsigned(receipt)}-{unsigned(line)}"
    if change == "D":
        return (key, None, None, None, None, None, None, None, "DELETE")
    movement = {"S": "SALE", "R": "RETURN"}[row[mapping["movement"][0]].strip().upper()]
    sign = -1 if movement == "RETURN" else 1
    result = {"sale_key": key, "movement": movement}
    for target in ("store_id", "sale_date", "sku", "units", "net_pence", "channel"):
        source, rule, default = mapping[target]
        value = row[source].strip()
        match rule:
            case "store":
                result[target] = store_code(value)
            case "date":
                result[target] = datetime.strptime(value, "%d/%m/%Y").date().isoformat()
            case "sku":
                if not value or len(value.upper()) > 32:
                    raise ValueError("Missing SKU or SKU longer than 32 characters")
                result[target] = value.upper()
            case "signed":
                result[target] = sign * unsigned(value)
            case "channel":
                channel = {"P": "STORE", "C": "CLICK_COLLECT"}[value.upper()] if value else default
                if channel not in {"STORE", "CLICK_COLLECT"}:
                    raise ValueError("Unsupported default channel")
                result[target] = channel
    if result["store_id"] != store_code(branch):
        raise ValueError("Store mapping conflicts with sale key")
    return (*[result[field] for field in FIELDS], "UPSERT")


def query(db, sql, args=()):
    cursor = db.cursor()
    try:
        cursor.execute(sql, args)
        return cursor.fetchall() if cursor.description else []
    finally:
        cursor.close()


def insert_rows(db, table, rows):
    if not rows:
        return
    placeholders = "(" + ", ".join("?" for _ in rows[0]) + ")"
    # Explicit VALUES batches avoid connector-created staging DDL inside the load transaction.
    for start in range(0, len(rows), 50):
        batch = rows[start:start + 50]
        values = ", ".join([placeholders] * len(batch))
        query(db, f"INSERT INTO {table} VALUES {values}", tuple(value for row in batch for value in row))


@contextmanager
def transaction(db):
    query(db, "BEGIN")
    try:
        yield
    except BaseException:
        db.rollback()
        raise
    else:
        db.commit()


def connect(args):
    if args.backend == "sqlite":
        return sqlite3.connect(args.db, isolation_level=None)
    import snowflake.connector

    options = {name.lower(): os.environ[f"SNOWFLAKE_{name}"] for name in
               ("ACCOUNT", "USER", "WAREHOUSE", "DATABASE", "SCHEMA")}
    for name in ("ROLE", "AUTHENTICATOR", "PASSWORD"):
        if f"SNOWFLAKE_{name}" in os.environ:
            options[name.lower()] = os.environ[f"SNOWFLAKE_{name}"]
    return snowflake.connector.connect(paramstyle="qmark", **options)


def initialize(db):
    for statement in (ROOT / "sql/warehouse.sql").read_text().split(";"):
        if statement.strip():
            query(db, statement)


def candidate(db, version):
    rows = query(db, f"""
        WITH ranked AS (
            SELECT *, ROW_NUMBER() OVER (PARTITION BY sale_key ORDER BY version_no DESC) AS row_rank
            FROM sale_history WHERE version_no <= ?
        )
        SELECT {PROJECTION} FROM ranked WHERE row_rank = 1 AND operation = 'UPSERT'
    """, (version,))
    return {row[0]: tuple(row) for row in rows}


def state(db):
    events = query(db, "SELECT event_no, active_version FROM control_event ORDER BY event_no DESC LIMIT 1")
    return tuple(events[0]) if events else (0, 0)


def load(db, batch, version, mode, source, workbook):
    source_hash, mapping_hash = digest(source), digest(workbook)
    mapping = read_mapping(workbook)
    rows = read_csv(source, SOURCE)
    rejects = []
    with transaction(db):
        existing = query(db, """SELECT version_no, mode, source_sha256, mapping_sha256, outcome, reject_detail
            FROM batch_audit WHERE batch_id = ?""", (batch,))
        if existing:
            if tuple(existing[0][:4]) != (version, mode, source_hash, mapping_hash):
                raise ValueError("Batch ID already exists with a different version, mode, source or mapping")
            return existing[0][4], json.loads(existing[0][5])
        latest = query(db, "SELECT COALESCE(MAX(version_no), 0) FROM sale_history")[0][0]
        if version != latest + 1 or (mode == "FULL") != (version == 1):
            raise ValueError("Load a full batch first, then sequential delta batches")
        previous = candidate(db, latest)
        seen, transformed = set(), []
        for line, row in enumerate(rows, 2):
            try:
                change = row["change"].strip().upper()
                if change not in ({"I"} if mode == "FULL" else {"I", "U", "D"}):
                    raise ValueError(f"Invalid operation {change!r} for {mode}")
                converted = convert(row, mapping, change)
                key = converted[0]
                if key in seen:
                    raise ValueError(f"Duplicate sale key {key}")
                seen.add(key)
                if (change == "I") == (key in previous):
                    raise ValueError(f"Operation {change} conflicts with key {key} in prior version")
                transformed.append((batch, version, *converted))
            except (KeyError, ValueError) as error:
                rejects.append({"line": line, "reason": str(error)})
        if not rows:
            rejects.append({"line": None, "reason": "Empty batch"})
        insert_rows(db, "raw_stage",
             [(batch, line, json.dumps(row, sort_keys=True)) for line, row in enumerate(rows, 2)])
        outcome = "REJECTED" if rejects else "LOADED"
        if not rejects:
            insert_rows(db, "sale_history", transformed)
        query(db, "INSERT INTO batch_audit VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
              (batch, version, mode, source_hash, mapping_hash, len(rows),
               0 if rejects else len(transformed), json.dumps(rejects), outcome, now()))
    return outcome, rejects


def totals(rows):
    groups = defaultdict(lambda: [0, 0, 0])
    for row in rows.values():
        bucket = groups[row[1]]
        bucket[0] += 1
        bucket[1] += row[5]
        bucket[2] += row[6]
    return groups


def reconcile(db, version, owner_file):
    expected = {}
    for row in read_csv(owner_file, set(FIELDS)):
        key = row["sale_key"]
        if key in expected:
            raise ValueError(f"Duplicate owner control key {key}")
        expected[key] = tuple(int(row[field]) if field in {"units", "net_pence"} else row[field]
                              for field in FIELDS)
    actual = candidate(db, version)
    source_totals, target_totals = totals(expected), totals(actual)
    store_checks = [
        {"store": store, "expected": source_totals[store], "target": target_totals[store]}
        for store in sorted(source_totals.keys() | target_totals.keys())
    ]
    missing = sorted(expected.keys() - actual.keys())
    extra = sorted(actual.keys() - expected.keys())
    differences = [
        {"key": key, "field": field, "expected": left, "target": right}
        for key in sorted(expected.keys() & actual.keys())
        for field, left, right in zip(FIELDS, expected[key], actual[key], strict=True)
        if left != right
    ]
    passed = bool(expected) and not (missing or extra or differences)
    return {"version": version, "owner_extract_sha256": digest(owner_file),
            "metrics": ["rows", "units", "net_pence"], "stores": store_checks,
            "missing": missing, "extra": extra, "field_differences": differences,
            "status": "PASS" if passed else "FAIL"}


def render(report):
    def money(pence):
        sign = "-" if pence < 0 else ""
        return f"{sign}£{abs(pence) // 100:,}.{abs(pence) % 100:02d}"

    lines = [f"# Retail cutover reconciliation for version {report['version']}", "",
             f"**Control result: {report['status']}**", "",
             "Compare the source-owner extract with the candidate reporting data. Returns are negative.",
             "Approval is recorded separately after review.", "",
             "| Store | Expected rows | Target rows | Expected units | Target units | Expected net | Target net |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    stores = report["stores"]
    summary = {"store": "**All stores**"}
    for name in ("expected", "target"):
        summary[name] = [sum(row[name][index] for row in stores) for index in range(3)]
    for row in [*stores, summary]:
        er, eu, en = row["expected"]
        ar, au, an = row["target"]
        lines.append(f"| {row['store']} | {er} | {ar} | {eu} | {au} | {money(en)} | {money(an)} |")
    lines += ["", f"- Missing keys: {len(report['missing'])}",
              f"- Unexpected keys: {len(report['extra'])}",
              f"- Field mismatches: {len(report['field_differences'])}", ""]
    if report["field_differences"]:
        lines += ["| Sale line | Field | Expected | Target |", "|---|---|---|---|"]
        for item in report["field_differences"][:10]:
            values = (str(item[key]).replace("|", "&#124;").replace("\n", " ")
                      for key in ("key", "field", "expected", "target"))
            lines.append("| " + " | ".join(values) + " |")
        lines.append("")
    lines.append("See the companion JSON for all exceptions and the owner-extract fingerprint.")
    return "\n".join(lines) + "\n"


def publish_reports(report, output):
    output.mkdir(parents=True, exist_ok=True)
    name = f"reconciliation-v{report['version']}"
    json_path = output / f"{name}.json"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (output / f"{name}.md").write_text(render(report), encoding="utf-8")
    return json_path


def switch(db, action, version, actor, report_path=None, owner_file=None):
    if not actor.strip() or len(actor) > 100:
        raise ValueError("Actor name is required")
    with transaction(db):
        event, active = state(db)
        if action == "PROMOTE":
            if version != active + 1:
                raise ValueError("Promote one version at a time")
            if not query(db, "SELECT batch_id FROM batch_audit WHERE version_no = ? AND outcome = 'LOADED'", (version,)):
                raise ValueError("Version needs a successful load")
            review = json.loads(report_path.read_text(encoding="utf-8"))
            if review["status"] != "PASS" or review != reconcile(db, version, owner_file):
                raise ValueError("Approval requires a passing reconciliation against current data and the owner extract")
            fingerprint = digest(report_path)
        else:
            if version != active - 1 or version < 0:
                raise ValueError("Roll back one active version at a time")
            fingerprint = None
        query(db, "INSERT INTO control_event VALUES (?, ?, ?, ?, ?, ?)",
              (event + 1, version, action, actor, fingerprint, now()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=("sqlite", "snowflake"), default="sqlite")
    parser.add_argument("--db", default="retail.db")
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("init")
    stage = commands.add_parser("load")
    stage.add_argument("batch")
    stage.add_argument("version", type=int)
    stage.add_argument("mode", choices=("FULL", "DELTA"))
    stage.add_argument("source", type=Path)
    stage.add_argument("--mapping", type=Path, default=ROOT / "fixtures/pos_mapping.xlsx")
    reports = commands.add_parser("reconcile")
    reports.add_argument("version", type=int)
    reports.add_argument("owner_file", type=Path)
    reports.add_argument("--output", type=Path, default=Path("reports"))
    promote = commands.add_parser("promote")
    promote.add_argument("version", type=int)
    promote.add_argument("actor")
    promote.add_argument("report", type=Path)
    promote.add_argument("owner_file", type=Path)
    rollback = commands.add_parser("rollback")
    rollback.add_argument("version", type=int)
    rollback.add_argument("actor")
    commands.add_parser("status")
    args = parser.parse_args()
    db = connect(args)
    try:
        match args.action:
            case "init":
                initialize(db)
            case "load":
                status, rejects = load(db, args.batch, args.version, args.mode, args.source, args.mapping)
                print(json.dumps({"status": status, "rejects": rejects}))
                return 2 if status == "REJECTED" else 0
            case "reconcile":
                report = reconcile(db, args.version, args.owner_file)
                print(publish_reports(report, args.output))
                return 2 if report["status"] == "FAIL" else 0
            case "promote":
                switch(db, "PROMOTE", args.version, args.actor, args.report, args.owner_file)
            case "rollback":
                switch(db, "ROLLBACK", args.version, args.actor)
            case "status":
                print(json.dumps({"active_version": state(db)[1],
                                  "serving_rows": query(db, "SELECT COUNT(*) FROM serving_sales")[0][0]}))
    except ValueError as error:
        parser.exit(2, f"{error}\n")
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
