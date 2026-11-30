"""Generate synthetic source exports and owner control extracts for a UK discount chain."""
import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

ROOT = Path(__file__).parent
FIXTURES = ROOT / "fixtures"
TARGET = ("sale_key", "store_id", "sale_date", "sku", "movement", "units", "net_pence", "channel")
SOURCE = ("store", "receipt", "line", "trading_day", "item", "type_code", "qty", "net_minor", "channel_code", "change")
MAPPING = [
    ("sale_key", "store+receipt+line", "key", "", "Normalized store plus receipt and line"),
    ("store_id", "store", "store", "", "Legacy numeric branch becomes UK plus three digits"),
    ("sale_date", "trading_day", "date", "", "DD/MM/YYYY to ISO date"),
    ("sku", "item", "sku", "", "Trim and uppercase"),
    ("movement", "type_code", "movement", "", "S = SALE, R = RETURN"),
    ("units", "qty", "signed", "", "Returns are negative. Legacy quantities are unsigned"),
    ("net_pence", "net_minor", "signed", "", "Use integer GBP pence. Returns are negative"),
    ("channel", "channel_code", "channel", "STORE", "P = STORE, C = CLICK_COLLECT, blank = STORE"),
]


def write_csv(name, fields, rows):
    with (FIXTURES / name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def main():
    full, expected = [], {}
    for store in range(1, 13):
        for receipt in range(1000, 1040):
            for line in (1, 2):
                sku = f"SKU-{receipt % 19:03}"
                returned = receipt % 9 == 0 and line == 2
                pickup = receipt % 7 == 0
                quantity = line
                total = (125 + receipt % 23) * quantity
                day = 20 + receipt % 3
                full.append((store, receipt, line, f"{day}/11/2026", f" {sku.lower()} ",
                             "R" if returned else "S", quantity, total, "C" if pickup else
                             "" if receipt % 2 else "P", "I"))
                key = f"UK{store:03}-{receipt}-{line}"
                expected[key] = (key, f"UK{store:03}", f"2026-11-{day}", sku,
                                 "RETURN" if returned else "SALE", -quantity if returned else quantity,
                                 -total if returned else total, "CLICK_COLLECT" if pickup else "STORE")
    write_csv("full.csv", SOURCE, full)
    write_csv("owner_full.csv", TARGET, expected.values())
    delta = [
        (1, 1000, 1, "21/11/2026", "sku-012", "S", 3, 600, "P", "U"),
        (2, 1001, 1, "", "", "", "", "", "", "D"),
        (12, 1040, 1, "23/11/2026", "sku-040", "R", 1, 399, "", "I"),
        (8, 1040, 1, "23/11/2026", "sku-040", "S", 2, 798, "C", "I"),
    ]
    write_csv("delta.csv", SOURCE, delta)
    invalid = list(delta)
    invalid[0] = (*delta[0][:8], "X", "U")
    write_csv("delta_rejected.csv", SOURCE, invalid)
    del expected["UK002-1001-1"]
    for row in [
        ("UK001-1000-1", "UK001", "2026-11-21", "SKU-012", "SALE", 3, 600, "STORE"),
        ("UK012-1040-1", "UK012", "2026-11-23", "SKU-040", "RETURN", -1, -399, "STORE"),
        ("UK008-1040-1", "UK008", "2026-11-23", "SKU-040", "SALE", 2, 798, "CLICK_COLLECT"),
    ]:
        expected[row[0]] = row
    write_csv("owner_delta.csv", TARGET, expected.values())
    book = Workbook()
    sheet = book.active
    sheet.title = "POS mapping"
    sheet.append(("target", "source", "rule", "default", "business_definition"))
    for row in MAPPING:
        sheet.append(row)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor="173449")
        cell.font = Font(bold=True, color="FFFFFF")
    for column, width in zip("ABCDE", (20, 24, 15, 15, 64)):
        sheet.column_dimensions[column].width = width
    book.save(FIXTURES / "pos_mapping.xlsx")


if __name__ == "__main__":
    main()
