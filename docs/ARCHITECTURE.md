# Customer Ledger Analytics on Microsoft Fabric — Architecture

**Pattern:** Medallion (Bronze → Silver → Gold) · **Load cadence:** Daily · **Storage:** Lakehouse `lh_bronze` + Lakehouse `lh_silver` + Warehouse `wh_ledger` (Gold)
**Data:** daily ledger files from 2 Nov 2026 onward (the monthly history files are not used)
**Transform tools:** PySpark notebook for cleaning · T-SQL script for the star schema · Data Pipeline for orchestration

---

## 1. High-level flow

```
 LOCAL PC                    LAKEHOUSES lh_bronze / lh_silver                 WAREHOUSE  wh_ledger                 SERVE
┌───────────────┐  gateway  ┌──────────────────────────┐  Notebook (PySpark) ┌──────────────────────────────┐   ┌─────────────────────┐
│D:\ledger data │──────────▶│ BRONZE  Files/raw/       │  nb_ledger_silver  │ GOLD  (schema dw)            │   │ Semantic model      │
│ ledger_       │  Copy     │   ledger_*.xlsx          │──────────┐         │  dw.dim_product              │   │ sm_ledger           │
│ YYYY-MM-DD    │  activity │                          │          ▼         │  dw.dim_town                 │──▶│ (Direct Lake on     │
│ .xlsx         │           │ SILVER  lh_silver Tables │  ledger             │  dw.dim_channel              │   │  Warehouse)         │
└───────────────┘           │   ledger (all detail)    │  ledger_totals      │  dw.dim_date                 │   │ DAX measures        │
                            │   ledger_totals          │  (new files only)   │  dw.fact_sales               │   │                     │
                            │                          │─────────────────────▶ SQL script reads Lakehouse   │   │   → Report          │
                            └──────────────────────────┘  cross-database SQL └──────────────────────────────┘   └─────────────────────┘
     ▲───────────────────── Data Pipeline  pl_ledger_daily  (scheduled daily) runs every step ─────────────────────────▲
```

## 2. Fabric items

| Item | Name | Purpose |
|---|---|---|
| Workspace | `ledger_` | Holds everything. Use the Trial capacity while it lasts; pause the F2 when idle. |
| On-premises data gateway | `gw-local-pc` | Lets the pipeline read the local folder on your PC. |
| Lakehouse | `lh_bronze` | Bronze: raw Excel files in `Files/raw/` (the date is in the file name). |
| Lakehouse | `lh_silver` | Silver: cleaned Delta tables (schemas not enabled, so tables sit in `dbo`). |
| Notebook | `nb_ledger_silver` | PySpark: parses Excel, fixes multi-row headers, splits detail rows from total rows, sets data types, appends new files to Silver. Run by the pipeline. |
| Dataflow Gen2 | `df_ledger_clean` | The first, UI-only version of the Silver cleaning. Kept for comparison; **not** in the pipeline. |
| Warehouse | `wh_ledger` | Gold star schema (schema `dw`), loaded by a T-SQL script run from the pipeline. |
| Data Pipeline | `pl_ledger_daily` | Orchestration and scheduling. |
| Semantic model | `sm_ledger` | Direct Lake on `wh_ledger.dw`. Relationships and DAX measures. |
| Report | `rpt_ledger` | One-page daily sales dashboard. |

## 3. Bronze: raw files (`lh_bronze` Files)

- **Source:** one Excel ledger per day on your PC (`D:\ledger data`), usually named `ledger_YYYY-MM-DD.xlsx`.
- **Ingestion:** one Copy activity, **Copy to Bronze**, reads the folder through the gateway. Its wildcard `*<date>*.xlsx` picks files whose name contains the run date, and copies them unchanged into `Files/raw/`.
- **Parameter:** `FileDate` (empty = today, otherwise a date as `yyyy-MM-dd`).
- **Rule:** files are never changed or deleted. Bronze is the permanent record, so any layer above it can always be rebuilt.
- **Backfill:** run the pipeline with `FileDate` set to the date you need.

## 4. Silver: clean data (`lh_silver`, built by a PySpark notebook)

`nb_ledger_silver` loads **only new files**. `lh_bronze` is the notebook's default lakehouse (its files appear at `/lakehouse/default/Files/raw`), and the output is written to `lh_silver`.

1. List the `.xlsx` files in `Files/raw`.
2. **New-file check:** read `DISTINCT source_file` from `lh_silver.ledger` (if the table exists). Files in Bronze but not in Silver are new. If there are none, the notebook exits with "No new files".
3. Read each new file's `Ledger` sheet with **pandas** (`header=5`: skip the title rows and the merged group-header row, use row 6 as the header), with every value read as text. Add `source_file` and `source_row_no` (the Excel row number, starting at 7). Spark has no built-in Excel reader, so pandas does the reading.
4. Combine the files into one table and convert it to a **Spark DataFrame**, with snake_case column names.
5. **Split the rows.** Detail rows (invoice matches `^(INV|CN)-`) go to `ledger`. Rows whose first column is `GRAND TOTAL` go to `ledger_totals` (kept for manual checks of the totals).
6. Clean: trim all text, use `initcap` on town and channel, remove thousands separators before casting numbers (`units` int, `unit_price`/`amount` decimal(18,2)), and convert the date text to `date`.
7. **Append** both tables (`mode("append")`). On the first run, append creates the tables.

| Output table | Write mode | Contents |
|---|---|---|
| `ledger` | Append (new files only) | All detail rows, snake_case columns |
| `ledger_totals` | Append (new files only) | One row per file: `source_file`, `total_units`, `total_amount` |

> **Why incremental?** Reading only new files keeps every run fast, however many files pile up in Bronze. Re-running is safe because already-loaded files are skipped. To reload a corrected file, delete its rows from both Silver tables and run the notebook again.
>
> **Alternative kept:** `df_ledger_clean` (Dataflow Gen2, UI only) produces the same output. It isn't scheduled. Don't run it against the same tables, or it overwrites the notebook's output.

## 5. Gold: star schema (Warehouse `wh_ledger`, schema `dw`, built with T-SQL)

A pipeline **Script activity** runs one T-SQL load script (`warehouse/load_gold.sql`) against the Warehouse. It reads Silver through **cross-database queries** (`SELECT … FROM lh_silver.dbo.ledger`). No copy step is needed because both items are in the same workspace. There are no stored procedures.

**Load pattern: insert only what's new.** Tables are created once and never dropped or emptied. Each run adds only the products, towns, channels and dates the Warehouse hasn't seen, and only the fact rows from files it hasn't loaded yet. Run time stays small as the data grows.

### Tables
| Table | Key | How it's loaded |
|---|---|---|
| `dw.dim_product` | `product_key` (surrogate), `product_code` (business key) | Insert products whose code isn't in the table yet |
| `dw.dim_town` | `town_key` (surrogate), `town_name` (business key) | Insert new towns |
| `dw.dim_channel` | `channel_key` (surrogate), `channel_name` (business key) | Insert new channels |
| `dw.dim_date` | `date_key` (yyyymmdd) + `full_date`, `year_number`, `month_number`, `month_name`, `day_name` | Insert dates from Silver that aren't in the table yet |
| `dw.fact_sales` | One row per ledger line: `date_key, product_key, town_key, channel_key, invoice_no, customer_name, units, unit_price, amount, source_file` | Insert rows whose `source_file` isn't in the fact table yet, looking up the surrogate keys by joining to the dimensions |

- **Surrogate keys** are generated as `MAX(existing key) + ROW_NUMBER()`, so existing keys never change. The fact table stores only these keys, so a business value (for example a product code) can change later without touching the fact rows.
- Primary and foreign keys are declared `NOT ENFORCED`: they document the fact → dimension relationships without slowing down loads.
- **Order matters:** dimensions first, then the fact, so every fact row finds its keys.
- **Safe to re-run:** files already in the fact table are skipped, and dimension members already present are skipped.
- **Trade-off (simplicity):** dimension rows are insert-only. A changed product name isn't updated automatically (no SCD handling).
- `dim_date` holds only dates that appear in the data (Sundays have no rows). The trade-off is that Power BI's "Mark as date table" needs every day, so the time-based measures use `dim_date` columns instead of relying on that setting.

## 6. Orchestration: `pl_ledger_daily`

**Parameter:** `FileDate` (see section 3). The **Set file date** activity turns it into `vFileDate`, using today's date (UTC) when it is empty.

```
[Set file date]
[Copy to Bronze]          ← gateway → lh_bronze Files/raw/
[Clean to Silver]         ← notebook appends new files to Silver
[Wait for SQL endpoint]   ← 60 seconds, lets the endpoint see the new rows
[Load Gold]               ← load_gold.sql: new dimension members, then new fact rows
```

- Activities are linked with **On success** arrows, so a failed step stops the run.
- **Why the Wait:** the Warehouse reads Silver through the lakehouse SQL analytics endpoint, which can take a short time to see rows a notebook has just written. If a run is ever too early, nothing is lost: the file isn't in `dw.fact_sales` yet, so the next run loads it.
- **Schedule:** daily, late evening (after that day's file is exported), because the run date defaults to today. Your PC and the gateway must be online at that time.
- **Backfill or re-run:** trigger the pipeline manually with `FileDate` set to a past date.
- **Semantic model:** Direct Lake picks up new Warehouse data automatically, so no refresh step is needed.

## 7. Semantic model (`sm_ledger`)

- **Relationships:** `fact_sales` → each dimension on the surrogate keys, many-to-one, single direction, active.
- **Measures** (stored on `fact_sales`, in display folders):
  - Totals: `Total Units`, `Total Sales`, `Avg Price`, `Invoice Count`
  - Monthly: `MTD Units`, `YTD Units`, `Prev Month Units`, `MoM Growth %`
  - Regional: `Region Share %`
  - Written with plain `CALCULATE` + `FILTER` on `dim_date` columns, because `dim_date` has no Sunday rows and so can't be marked as a date table.
- **Copilot:** not used, because this project runs on a free trial capacity. The measures already have descriptions, and the key columns are hidden.

## 8. How the daily design handles common situations

| Situation | What happens |
|---|---|
| Normal day | Bronze copies that day's file, Silver appends it, Gold inserts its rows |
| Re-running a day | Silver and Gold both skip files they already have, so nothing is duplicated |
| Sunday (no file) | Nothing is copied, the notebook exits with "No new files", Gold has nothing new to load |
| Corrected file | Delete its rows from Silver and from `dw.fact_sales`, put the corrected file in the source folder, re-run with that `FileDate` |

## 9. Repository layout

```
README.md
/docs/                         architecture and screenshots
/sample-data/                  synthetic daily ledger files
/scripts/                      sample data generator
/notebooks/                    nb_ledger_silver
/pipeline/                     pl_ledger_daily
/warehouse/                    tables.sql (run once), load_gold.sql (run by the pipeline)
/semantic-model/               sm_ledger (TMDL)
/report/                       rpt_ledger (PBIR)
```

## 10. Build order

1. Create sample data (synthetic daily files with messy headers and total rows). Done.
2. Create the workspace items: `lh_bronze`, `lh_silver`, `wh_ledger`, task flow. Then set up the gateway and its connection. Done.
3. Build Bronze: the Copy pipeline from the local folder. Done.
4. Build Silver: the notebook `nb_ledger_silver` (new files only). Done.
5. Build Gold tables: schema `dw` and the five tables with surrogate keys. Done.
6. Build the Gold load script (insert new rows only). Done.
7. Wire up the pipeline. Done.
8. Build the semantic model and measures. Done.
9. Build the report. Done.
10. Copilot setup. Skipped (needs a paid capacity).
11. Publish the project to GitHub with a README and screenshots.
