"""
Generate synthetic customer-ledger Excel files for the Fabric portfolio project.

Output (under sample-data/local-source/):
  history/ledger_YYYY-MM.xlsx      65 monthly files, Jun 2021 - Oct 2026 (one-time backfill)
  daily/ledger_YYYY-MM-DD.xlsx     one file per trading day, 1 Nov 2026 onward (no Sundays)
  test-cases/                      deliberately broken files to test the data-quality check

Each workbook mimics an ERP export: title rows, a two-row (merged) header, detail lines,
daily subtotal rows, a grand total row, a footer, and some messy values
(inconsistent casing/whitespace, numbers stored as text, credit notes).

Run:  python scripts/generate_sample_data.py                    (daily files up to 24 Nov 2026)
      python scripts/generate_sample_data.py --end 2026-11-30    (extend the daily files)
The seed is fixed, so files for earlier days are identical on every run.
"""
from __future__ import annotations

import argparse
import calendar
import random
import shutil
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

SEED = 42
ROOT = Path(__file__).resolve().parent.parent / "sample-data" / "local-source"
HISTORY_START = (2021, 6)   # 65 months -> Jun 2021 .. Oct 2026
HISTORY_MONTHS = 65
DAILY_START = date(2026, 11, 1)
DAILY_END = date(2026, 11, 24)   # default; override with --end
COMPANY = "Contoso Consumer Goods Ltd."   # fictional

# ---------------------------------------------------------------- reference data
TOWNS = {  # town -> region (fictional towns)
    "Northfield": "North", "Ashbury": "North", "Kingsbrook": "North",
    "Riverside": "South", "Marlow Bay": "South", "Southgate": "South",
    "Eastwick": "East", "Fenwood": "East", "Oakridge": "East",
    "Westhaven": "West", "Cliffton": "West", "Elmstead": "West",
    "Central City": "Central", "Millbrook": "Central", "Stonebridge": "Central",
}
TOWN_WEIGHTS = [8, 4, 3, 7, 3, 4, 6, 3, 4, 5, 3, 2, 10, 5, 3]

CHANNELS = {"Retail": 45, "Wholesale": 25, "Online": 18, "Distributor": 12}

PRODUCTS = [  # code, name, category, base price (2021)
    ("BEV-001", "Sparkling Water 500ml", "Beverages", 0.80),
    ("BEV-002", "Orange Juice 1L", "Beverages", 2.10),
    ("BEV-003", "Cola 1.5L", "Beverages", 1.60),
    ("BEV-004", "Green Tea 25 bags", "Beverages", 2.40),
    ("SNK-001", "Salted Crisps 150g", "Snacks", 1.20),
    ("SNK-002", "Chocolate Bar 50g", "Snacks", 0.90),
    ("SNK-003", "Oat Biscuits 300g", "Snacks", 1.75),
    ("SNK-004", "Mixed Nuts 200g", "Snacks", 3.20),
    ("DRY-001", "Whole Milk 1L", "Dairy", 1.05),
    ("DRY-002", "Greek Yogurt 500g", "Dairy", 2.30),
    ("DRY-003", "Cheddar Cheese 250g", "Dairy", 2.90),
    ("DRY-004", "Butter 200g", "Dairy", 1.95),
    ("PRC-001", "Shampoo 400ml", "Personal Care", 3.60),
    ("PRC-002", "Toothpaste 100ml", "Personal Care", 1.80),
    ("PRC-003", "Hand Soap 250ml", "Personal Care", 1.40),
    ("HHD-001", "Dish Liquid 750ml", "Household", 1.90),
    ("HHD-002", "Laundry Powder 2kg", "Household", 6.50),
    ("HHD-003", "Paper Towels 4pk", "Household", 3.10),
    ("HHD-004", "Bin Bags 30pk", "Household", 2.20),
    ("HHD-005", "Glass Cleaner 500ml", "Household", 2.60),
]
PRODUCT_WEIGHTS = [9, 6, 8, 3, 7, 9, 5, 3, 9, 5, 4, 5, 3, 4, 4, 4, 3, 3, 3, 2]

CUSTOMER_PREFIX = ["Corner", "Fresh", "Value", "Prime", "Sunrise", "Metro", "Green",
                   "Family", "Quick", "Golden", "Daily", "Urban"]
CUSTOMER_SUFFIX = ["Mart", "Grocers", "Stores", "Traders", "Supermarket", "Express",
                   "Wholesale Co.", "Foods", "Outlet", "Retail"]

HEADER_GROUPS = [  # (label, first col, last col) on header row 1
    ("Transaction", 1, 2), ("Customer", 3, 5), ("Product", 6, 8),
    ("Sales", 9, 9), ("Quantity & Value", 10, 12),
]
HEADER_COLS = ["Date", "Invoice No", "Customer Name", "Town", "Region",
               "Product Code", "Product Name", "Category", "Channel",
               "Units", "Unit Price", "Amount"]

rng = random.Random(SEED)


def build_customers() -> list[tuple[str, str]]:
    """~120 customers, each tied to one town."""
    names, out = set(), []
    towns = list(TOWNS)
    while len(out) < 120:
        name = f"{rng.choice(CUSTOMER_PREFIX)} {rng.choice(CUSTOMER_SUFFIX)}"
        town = rng.choices(towns, TOWN_WEIGHTS)[0]
        key = f"{name} - {town}"
        if key not in names:
            names.add(key)
            out.append((f"{name} {town}" if rng.random() < 0.3 else name, town))
    return out


CUSTOMERS = build_customers()


# ---------------------------------------------------------------- messiness helpers
def messy_town(t: str) -> str:
    r = rng.random()
    if r < 0.06:
        return t.upper()
    if r < 0.10:
        return t.lower()
    if r < 0.15:
        return f" {t}  "
    return t


def messy_channel(c: str) -> str:
    r = rng.random()
    if r < 0.05:
        return c.upper()
    if r < 0.09:
        return c.lower()
    if r < 0.12:
        return f"{c} "
    return c


def maybe_text(n: float, fmt: str) -> float | str:
    """~1% of numbers exported as text, like real ERP dumps."""
    return format(n, fmt) if rng.random() < 0.01 else n


# ---------------------------------------------------------------- transaction model
def price_for(base: float, d: date) -> float:
    years = (d - date(2021, 6, 1)).days / 365.25
    return round(base * (1.045 ** years), 2)          # ~4.5% yearly inflation


def lines_for_day(d: date, invoice_seq: list[int]) -> list[dict]:
    """Generate one day's ledger lines."""
    months = (d.year - 2021) * 12 + d.month - 6
    trend = 1 + 0.012 * months                          # steady business growth
    season = 1 + 0.18 * (d.month in (11, 12)) - 0.08 * (d.month in (1, 2))
    weekday = 0.7 if d.weekday() == 5 else 1.0          # quieter Saturdays
    n_invoices = max(3, int(rng.gauss(14, 3) * trend * season * weekday))

    rows = []
    for _ in range(n_invoices):
        cust, town = rng.choice(CUSTOMERS)
        channel = rng.choices(list(CHANNELS), list(CHANNELS.values()))[0]
        credit = rng.random() < 0.02
        invoice_seq[0] += 1
        inv = f"{'CN' if credit else 'INV'}-{d:%y%m}-{invoice_seq[0]:06d}"
        for _ in range(rng.randint(1, 4)):
            code, name, cat, base = rng.choices(PRODUCTS, PRODUCT_WEIGHTS)[0]
            mult = {"Wholesale": 6, "Distributor": 10}.get(channel, 1)
            units = rng.randint(1, 12) * mult
            if credit:
                units = -rng.randint(1, 6)
            price = price_for(base, d)
            if channel in ("Wholesale", "Distributor"):
                price = round(price * 0.88, 2)
            rows.append(dict(date=d, invoice=inv, customer=cust, town=town,
                             region=TOWNS[town], code=code, product=name, category=cat,
                             channel=channel, units=units, price=price,
                             amount=round(units * price, 2)))
    return rows


# ---------------------------------------------------------------- workbook writer
THIN = Side(style="thin", color="999999")
HDR_FILL = PatternFill("solid", fgColor="1F4E78")
SUB_FILL = PatternFill("solid", fgColor="DDEBF7")
TOT_FILL = PatternFill("solid", fgColor="FCE4D6")


def write_workbook(path: Path, title_period: str, days: list[tuple[date, list[dict]]],
                   with_subtotals: bool, corrupt_total: bool = False) -> int:
    wb = Workbook()
    ws = wb.active
    ws.title = "Ledger"

    ws["A1"] = f"{COMPANY} - Customer Sales Ledger"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"Period: {title_period}"
    ws["A3"] = f"Exported: {datetime.now():%d-%b-%Y %H:%M}   |   Currency: USD"
    ws["A3"].font = Font(italic=True, color="666666")
    # row 4 left blank on purpose

    for label, c1, c2 in HEADER_GROUPS:                  # header row 1 (row 5)
        cell = ws.cell(row=5, column=c1, value=label)
        if c2 > c1:
            ws.merge_cells(start_row=5, start_column=c1, end_row=5, end_column=c2)
    for i, h in enumerate(HEADER_COLS, start=1):           # header row 2 (row 6)
        ws.cell(row=6, column=i, value=h)
    for r in (5, 6):
        for c in range(1, 13):
            cell = ws.cell(row=r, column=c)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = HDR_FILL
            cell.alignment = Alignment(horizontal="center")
            cell.border = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)

    r = 7
    grand_units, grand_amount, n_detail = 0, 0.0, 0
    for d, rows in days:
        day_units, day_amount = 0, 0.0
        for x in rows:
            vals = [x["date"], x["invoice"], x["customer"], messy_town(x["town"]),
                    x["region"], x["code"], x["product"], x["category"],
                    messy_channel(x["channel"]), maybe_text(x["units"], "d"),
                    maybe_text(x["price"], ".2f"), maybe_text(x["amount"], ",.2f")]
            for c, v in enumerate(vals, start=1):
                ws.cell(row=r, column=c, value=v)
            ws.cell(row=r, column=1).number_format = "dd-mmm-yyyy"
            ws.cell(row=r, column=11).number_format = "#,##0.00"
            ws.cell(row=r, column=12).number_format = "#,##0.00"
            day_units += x["units"]
            day_amount += x["amount"]
            n_detail += 1
            r += 1
        grand_units += day_units
        grand_amount += day_amount
        if with_subtotals:
            ws.cell(row=r, column=1, value=f"Subtotal {d:%d-%b-%Y}")
            ws.cell(row=r, column=10, value=day_units)
            ws.cell(row=r, column=12, value=round(day_amount, 2)).number_format = "#,##0.00"
            for c in range(1, 13):
                ws.cell(row=r, column=c).fill = SUB_FILL
                ws.cell(row=r, column=c).font = Font(bold=True)
            r += 1
            if rng.random() < 0.3:                         # random blank spacer rows
                r += 1

    r += 1                                                 # blank row before total
    if corrupt_total:
        grand_units += 25
        grand_amount += 199.99
    ws.cell(row=r, column=1, value="GRAND TOTAL")
    ws.cell(row=r, column=10, value=grand_units)
    ws.cell(row=r, column=12, value=round(grand_amount, 2)).number_format = "#,##0.00"
    for c in range(1, 13):
        ws.cell(row=r, column=c).fill = TOT_FILL
        ws.cell(row=r, column=c).font = Font(bold=True)
    r += 2
    ws.cell(row=r, column=1, value=f"*** End of report - {n_detail} lines ***").font = Font(italic=True)
    ws.cell(row=r + 1, column=1, value="Confidential - for internal use only").font = Font(italic=True, color="999999")

    widths = [13, 17, 26, 14, 9, 12, 24, 14, 12, 8, 10, 12]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[ws.cell(row=6, column=i).column_letter].width = w
    ws.freeze_panes = "A7"

    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return n_detail


def trading_days(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() != 6:                               # no trading on Sundays
            out.append(d)
        d += timedelta(days=1)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate synthetic ledger Excel files.")
    ap.add_argument("--end", type=date.fromisoformat, default=DAILY_END,
                    help="last daily file date, YYYY-MM-DD (default %(default)s)")
    daily_end = ap.parse_args().end

    if ROOT.exists():
        shutil.rmtree(ROOT)
    invoice_seq = [0]
    total_lines = 0

    # history: 65 monthly files
    y, m = HISTORY_START
    for _ in range(HISTORY_MONTHS):
        first = date(y, m, 1)
        last = date(y, m, calendar.monthrange(y, m)[1])
        days = [(d, lines_for_day(d, invoice_seq)) for d in trading_days(first, last)]
        total_lines += write_workbook(
            ROOT / "history" / f"ledger_{y}-{m:02d}.xlsx",
            f"{first:%d-%b-%Y} to {last:%d-%b-%Y}", days, with_subtotals=True)
        m += 1
        if m == 13:
            y, m = y + 1, 1
    print(f"history: {HISTORY_MONTHS} files")

    # daily files
    daily = trading_days(DAILY_START, daily_end)
    for d in daily:
        total_lines += write_workbook(
            ROOT / "daily" / f"ledger_{d:%Y-%m-%d}.xlsx",
            f"{d:%d-%b-%Y}", [(d, lines_for_day(d, invoice_seq))], with_subtotals=False)
    print(f"daily:   {len(daily)} files ({DAILY_START} .. {daily_end}, Sundays skipped)")

    # test case: total row doesn't match the detail lines
    bad = daily_end + timedelta(days=1)   # the day after the last real file
    write_workbook(ROOT / "test-cases" / f"ledger_{bad:%Y-%m-%d}_BAD_TOTAL.xlsx",
                   f"{bad:%d-%b-%Y}", [(bad, lines_for_day(bad, invoice_seq))],
                   with_subtotals=False, corrupt_total=True)
    print("test-cases: 1 file (grand total deliberately wrong)")
    print(f"total detail lines (excl. test case): {total_lines:,}")


if __name__ == "__main__":
    main()
