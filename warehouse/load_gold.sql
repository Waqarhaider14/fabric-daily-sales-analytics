-- =====================================================================
-- wh_ledger : Gold load (run by the pipeline Script activity, every run)
-- Pattern: insert only what's new. Nothing is deleted or rebuilt.
-- Order: dimensions first, then the fact.
-- =====================================================================

-- 1. PRODUCTS: add products whose code isn't in the table yet
INSERT INTO dw.dim_product (product_key, product_code, product_name, category)
SELECT
    (SELECT ISNULL(MAX(product_key), 0) FROM dw.dim_product)
        + ROW_NUMBER() OVER (ORDER BY product_code),         -- new surrogate key
    product_code,
    product_name,
    category
FROM (
    SELECT product_code, MAX(product_name) AS product_name, MAX(category) AS category
    FROM lh_silver.dbo.ledger
    WHERE product_code NOT IN (SELECT product_code FROM dw.dim_product)
    GROUP BY product_code                                    -- one row per product
) AS new_products;

-- 2. TOWNS
INSERT INTO dw.dim_town (town_key, town_name, region)
SELECT
    (SELECT ISNULL(MAX(town_key), 0) FROM dw.dim_town)
        + ROW_NUMBER() OVER (ORDER BY town),
    town,
    region
FROM (
    SELECT town, MAX(region) AS region
    FROM lh_silver.dbo.ledger
    WHERE town NOT IN (SELECT town_name FROM dw.dim_town)
    GROUP BY town
) AS new_towns;

-- 3. CHANNELS
INSERT INTO dw.dim_channel (channel_key, channel_name)
SELECT
    (SELECT ISNULL(MAX(channel_key), 0) FROM dw.dim_channel)
        + ROW_NUMBER() OVER (ORDER BY channel),
    channel
FROM (
    SELECT DISTINCT channel
    FROM lh_silver.dbo.ledger
    WHERE channel NOT IN (SELECT channel_name FROM dw.dim_channel)
) AS new_channels;

-- 4. DATES: date_key is the date as a number (yyyymmdd)
INSERT INTO dw.dim_date (date_key, full_date, year_number, month_number, month_name, day_name)
SELECT DISTINCT
    YEAR([date]) * 10000 + MONTH([date]) * 100 + DAY([date]),
    [date],
    YEAR([date]),
    MONTH([date]),
    DATENAME(month, [date]),
    DATENAME(weekday, [date])
FROM lh_silver.dbo.ledger
WHERE [date] NOT IN (SELECT full_date FROM dw.dim_date);

-- 5. FACT: add rows from files not loaded yet, swapping text values for keys
INSERT INTO dw.fact_sales
    (date_key, product_key, town_key, channel_key, invoice_no, customer_name,
     units, unit_price, amount, source_file)
SELECT
    d.date_key,
    p.product_key,
    t.town_key,
    c.channel_key,
    l.invoice_no,
    l.customer_name,
    l.units,
    l.unit_price,
    l.amount,
    l.source_file
FROM lh_silver.dbo.ledger AS l
JOIN dw.dim_date    AS d ON d.full_date    = l.[date]
JOIN dw.dim_product AS p ON p.product_code = l.product_code
JOIN dw.dim_town    AS t ON t.town_name    = l.town
JOIN dw.dim_channel AS c ON c.channel_name = l.channel
WHERE l.source_file NOT IN (SELECT DISTINCT source_file FROM dw.fact_sales);
