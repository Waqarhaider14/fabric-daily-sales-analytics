# Sample data

These are synthetic customer-ledger exports for a fictional company, "Contoso Consumer Goods Ltd.". [`scripts/generate_sample_data.py`](../scripts/generate_sample_data.py) creates them (fixed seed, so the numbers are reproducible).
`local-source/` stands in for the folder on the local PC that the pipeline reads through the on-premises data gateway.

| Folder | Files | Purpose |
|---|---|---|
| `local-source/history/` | 65 monthly files, `ledger_2021-06.xlsx` … `ledger_2026-10.xlsx` | **Not used** (daily files only), and not in the repository |
| `local-source/daily/` | 32 daily files, `ledger_2026-11-02.xlsx` … `ledger_2026-12-08.xlsx` | Daily loads. Sundays have no file, to test the "no file today" path |
| `local-source/test-cases/` | `ledger_2026-12-09_BAD_TOTAL.xlsx` | Grand total deliberately wrong, for manual checks. The current pipeline doesn't detect it. |

Total: about 79,700 detail lines (2,536 in the daily files).

## Sheet layout (`Ledger` sheet)

| Row | Contents |
|---|---|
| 1–3 | Title, period, export timestamp. **Skip these rows.** |
| 4 | Blank |
| 5 | Header row 1: group labels in merged cells (`Transaction`, `Customer`, `Product`, `Sales`, `Quantity & Value`) |
| 6 | Header row 2: real column names |
| 7+ | Detail lines |
| … | **Monthly files only:** a `Subtotal dd-Mmm-yyyy` row after each day, sometimes followed by a blank row |
| end | Blank row, then `GRAND TOTAL` (units and amount), then two footer text rows |

Columns: `Date, Invoice No, Customer Name, Town, Region, Product Code, Product Name, Category, Channel, Units, Unit Price, Amount`

## Messiness the Silver notebook has to handle

- Two-row header with merged group cells, plus title rows above it
- Subtotal, grand total, blank and footer rows mixed in with the data. **Rule:** a detail row is one where `Invoice No` starts with `INV-` or `CN-`.
- Town names in inconsistent case or with extra spaces (`OAKRIDGE`, `oakridge`, `" Oakridge  "`)
- Channel names in inconsistent case or with trailing spaces (`ONLINE`, `retail`, `"Wholesale "`)
- About 1% of `Units`, `Unit Price` and `Amount` values stored as **text** (for example `"1,234.56"`)
- Credit notes (`CN-…` invoices) with **negative** units and amounts, about 2% of invoices

## Reference values (after cleaning)

- **Towns (15) and regions (5):** North (Northfield, Ashbury, Kingsbrook), South (Riverside, Marlow Bay, Southgate), East (Eastwick, Fenwood, Oakridge), West (Westhaven, Cliffton, Elmstead), Central (Central City, Millbrook, Stonebridge)
- **Channels (4):** Retail, Wholesale, Online, Distributor
- **Products (20)** in 5 categories: Beverages, Snacks, Dairy, Personal Care, Household
- **Built-in patterns for the measures:** steady growth over time, a November–December peak, a January–February dip, quieter Saturdays, about 4.5% price inflation per year, and wholesale/distributor discounts

## Checks
For every file except the test case, the sum of detail-line `Units` and `Amount` equals the `GRAND TOTAL` row. This was verified for all 85 files.

To regenerate the files:

```powershell
python scripts/generate_sample_data.py
```

To create more daily files (for example up to 30 Nov), pass `--end`. Earlier files come out identical because the seed is fixed:

```powershell
python scripts/generate_sample_data.py --end 2026-11-30
```
