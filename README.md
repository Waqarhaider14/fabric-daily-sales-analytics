# End-to-End Sales Data Platform on Microsoft Fabric

A data engineering project that turns messy daily Excel sales files into a clean star schema, a semantic model and a Power BI dashboard. It uses a medallion architecture: Bronze, Silver and Gold.

**Stack:** Microsoft Fabric · Data Factory pipelines · PySpark · Delta Lake · T-SQL · Fabric Warehouse · Direct Lake · DAX · Power BI · Git

![Daily Sales Dashboard](docs/images/report.png)

> All data is synthetic, created by [a script](scripts/generate_sample_data.py) for a fictional company.

## The problem

A company exports one Excel sales ledger per day. The files are hard to report on: they have title rows, two-row headers, total rows, inconsistent town names, and numbers stored as text. Combining them by hand is slow and error-prone.

## The solution

### Medallion architecture

The data moves through three layers: **Bronze** keeps the raw files, **Silver** cleans them, and **Gold** holds tables ready for reporting.

![Medallion architecture in the Fabric workspace](docs/images/medallion-architecture.png)

| Layer | Fabric item | What happens |
|---|---|---|
| Bronze | Lakehouse `lh_bronze` | Keeps the original Excel files unchanged |
| Silver | Lakehouse `lh_silver`, [notebook](notebooks/nb_ledger_silver.ipynb) | Removes title and total rows, fixes text and data types |
| Gold | Warehouse `wh_ledger`, [SQL](warehouse/load_gold.sql) | Builds 1 fact and 4 dimension tables with surrogate keys |
| Orchestration | [Pipeline](pipeline/pl_ledger_daily.json) `pl_ledger_daily` | Runs daily on a schedule and stops if a step fails |
| Model | [Semantic model](semantic-model/sm_ledger.SemanticModel) `sm_ledger` | Relationships and DAX measures |
| Report | [Report](report/rpt_ledger.Report) `rpt_ledger` | One-page sales dashboard |

### Daily pipeline

One pipeline moves new files from the local PC to Gold. It runs **automatically every day at 11 PM (Pakistan time)** on a Fabric schedule, after that day's file is saved. Each step starts only if the one before it succeeds. It can also be run for a past date to backfill missing data.

![Daily pipeline in Microsoft Fabric](docs/images/daily-pipeline.png)

| Step | What it does |
|---|---|
| **Set file date** | Uses today's date (UTC), or a date passed in for a backfill |
| **Copy to Bronze** | Copies that day's Excel file through the on-premises gateway |
| **Clean to Silver** | Runs the PySpark notebook on new files only |
| **Wait for SQL endpoint** | Waits 60 seconds so the Warehouse can see the new rows |
| **Load Gold** | Runs the T-SQL script that fills the star schema |

### Semantic model

The model is a **star schema**: `fact_sales` in the middle, with four dimension tables around it. All relationships are one-to-many, and the key columns are hidden from report users.

![Semantic model star schema](docs/images/semantic-model.png)

Each row in `fact_sales` is one line of a sales ledger. The model uses Direct Lake, so new Gold data reaches the report without a separate import refresh, and has 9 DAX measures for totals, monthly trends and regional share.

## Key design choices

| Choice | Why |
|---|---|
| **Scheduled daily run** | New files reach the report without any manual step |
| **Load only new files** | Each run stays fast, and re-running doesn't load a file twice |
| **Surrogate keys** | Fact rows stay linked even if a business value changes |
| **PySpark for Silver, T-SQL for Gold** | Python handles messy Excel well; SQL suits joins and star schemas |
| **Direct Lake** | The report reads Warehouse data without a separate import refresh |

## Result

| Check (2 Nov – 8 Dec 2026) | Value |
|---|---|
| Files loaded | 32 |
| Sales lines | 2,536 |
| Total units | 50,064 |
| Total sales | $109,322.39 |

The daily file totals matched each file's own `GRAND TOTAL` row, and the report shows the same overall totals.

## Known limits

- Changed product or town details aren't updated automatically, because dimensions only add new rows.
- The scheduled run needs the local PC and gateway to be online at 11 PM.
- If a file is corrected, its old rows must be deleted before it is loaded again.
- The date table has only days with sales, so time measures use plain DAX filters instead of built-in time intelligence.

## Skills shown

Microsoft Fabric · Data Pipelines · PySpark · T-SQL · Star schema modelling · DAX · Direct Lake · Power BI

More detail: [architecture](docs/ARCHITECTURE.md) · [sample data](sample-data/README.md)

> Workspace IDs in the exported Fabric files are replaced with placeholders.
