-- =====================================================================
-- wh_ledger : Gold tables (run ONCE)
-- Run in the Warehouse query editor. Run CREATE SCHEMA on its own first
-- if the dw schema doesn't exist yet:   CREATE SCHEMA dw;
-- =====================================================================

-- 1. Remove the old versions (one time only)
DROP TABLE IF EXISTS dw.fact_sales;
DROP TABLE IF EXISTS dw.dim_product;
DROP TABLE IF EXISTS dw.dim_town;
DROP TABLE IF EXISTS dw.dim_channel;
DROP TABLE IF EXISTS dw.dim_date;

-- 2. Dimensions: surrogate key + business key + attributes
CREATE TABLE dw.dim_product (
    product_key   int           NOT NULL,   -- surrogate key
    product_code  varchar(20)   NOT NULL,   -- business key
    product_name  varchar(100)  NOT NULL,
    category      varchar(50)   NOT NULL
);

CREATE TABLE dw.dim_town (
    town_key   int          NOT NULL,       -- surrogate key
    town_name  varchar(50)  NOT NULL,       -- business key
    region     varchar(30)  NOT NULL
);

CREATE TABLE dw.dim_channel (
    channel_key   int          NOT NULL,    -- surrogate key
    channel_name  varchar(30)  NOT NULL     -- business key
);

CREATE TABLE dw.dim_date (
    date_key      int          NOT NULL,    -- 20261205
    full_date     date         NOT NULL,
    year_number   int          NOT NULL,
    month_number  int          NOT NULL,
    month_name    varchar(10)  NOT NULL,
    day_name      varchar(10)  NOT NULL
);

-- 3. Fact: one row per ledger line, keys only + numbers
CREATE TABLE dw.fact_sales (
    date_key       int            NOT NULL,
    product_key    int            NOT NULL,
    town_key       int            NOT NULL,
    channel_key    int            NOT NULL,
    invoice_no     varchar(30)    NOT NULL,
    customer_name  varchar(100)   NOT NULL,
    units          int            NOT NULL,
    unit_price     decimal(18,2)  NOT NULL,
    amount         decimal(18,2)  NOT NULL,
    source_file    varchar(200)   NOT NULL
);

-- 4. Primary keys and foreign keys (documentation; Fabric doesn't enforce them)
ALTER TABLE dw.dim_product ADD CONSTRAINT pk_dim_product PRIMARY KEY NONCLUSTERED (product_key) NOT ENFORCED;
ALTER TABLE dw.dim_town    ADD CONSTRAINT pk_dim_town    PRIMARY KEY NONCLUSTERED (town_key)    NOT ENFORCED;
ALTER TABLE dw.dim_channel ADD CONSTRAINT pk_dim_channel PRIMARY KEY NONCLUSTERED (channel_key) NOT ENFORCED;
ALTER TABLE dw.dim_date    ADD CONSTRAINT pk_dim_date    PRIMARY KEY NONCLUSTERED (date_key)    NOT ENFORCED;

ALTER TABLE dw.fact_sales ADD CONSTRAINT fk_fact_date    FOREIGN KEY (date_key)    REFERENCES dw.dim_date (date_key)       NOT ENFORCED;
ALTER TABLE dw.fact_sales ADD CONSTRAINT fk_fact_product FOREIGN KEY (product_key) REFERENCES dw.dim_product (product_key) NOT ENFORCED;
ALTER TABLE dw.fact_sales ADD CONSTRAINT fk_fact_town    FOREIGN KEY (town_key)    REFERENCES dw.dim_town (town_key)       NOT ENFORCED;
ALTER TABLE dw.fact_sales ADD CONSTRAINT fk_fact_channel FOREIGN KEY (channel_key) REFERENCES dw.dim_channel (channel_key) NOT ENFORCED;
