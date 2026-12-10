# Daily Sales Analytics on Microsoft Fabric

An end-to-end data project: messy daily Excel sales ledgers go in, and a clean star schema, semantic model and Power BI dashboard come out.

![Daily Sales Dashboard](docs/images/report.png)

> All data is synthetic, created by [a script](scripts/generate_sample_data.py) for a fictional company.

## The problem

A company exports one Excel sales ledger per day. The files are hard to report on: they have title rows, two-row headers, total rows, inconsistent town names, and numbers stored as text. Combining them by hand is slow and error-prone.

## The solution

```mermaid
flowchart LR
    A["Excel files<br/>(local PC)"] -->|Gateway + Copy| B["Bronze<br/>raw files"]
    B -->|PySpark notebook| C["Silver<br/>clean table"]
    C -->|T-SQL script| D["Gold<br/>star schema"]
    D -->|Direct Lake| E["Semantic model<br/>9 DAX measures"]
    E --> F["Power BI report"]
```

One Data Pipeline runs the steps from the Excel files to Gold. Direct Lake then shows the new data in the report.

| Layer | Fabric item | What happens |
|---|---|---|
| Bronze | Lakehouse `lh_bronze` | Keeps the original Excel files unchanged |
| Silver | Lakehouse `lh_silver`, [notebook](notebooks/nb_ledger_silver.ipynb) | Removes title and total rows, fixes text and data types |
| Gold | Warehouse `wh_ledger`, [SQL](warehouse/load_gold.sql) | Builds 1 fact and 4 dimension tables with surrogate keys |
| Orchestration | [Pipeline](pipeline/pl_ledger_daily.json) `pl_ledger_daily` | Runs the steps in order and stops if one fails |
| Model | [Semantic model](semantic-model/sm_ledger.SemanticModel) `sm_ledger` | Relationships and DAX measures |
| Report | [Report](report/rpt_ledger.Report) `rpt_ledger` | One-page sales dashboard |

## Star schema

```mermaid
erDiagram
    dim_date    ||--o{ fact_sales : date_key
    dim_product ||--o{ fact_sales : product_key
    dim_town    ||--o{ fact_sales : town_key
    dim_channel ||--o{ fact_sales : channel_key
```

Each row in `fact_sales` is one line of a sales ledger.

## Key design choices

| Choice | Why |
|---|---|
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
- If a file is corrected, its old rows must be deleted before it is loaded again.
- The date table has only days with sales, so time measures use plain DAX filters instead of built-in time intelligence.

## Skills shown

Microsoft Fabric · Data Pipelines · PySpark · T-SQL · Star schema modelling · DAX · Direct Lake · Power BI

More detail: [architecture](docs/ARCHITECTURE.md) · [sample data](sample-data/README.md)

> Workspace IDs in the exported Fabric files are replaced with placeholders.
