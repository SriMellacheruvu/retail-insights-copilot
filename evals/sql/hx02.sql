-- Real growth, food services and drinking places, 2024 vs 2023: annual NSA sales growth
-- minus annual-average food-away-from-home CPI growth
WITH sales AS (
  SELECT year(month) AS yr, sum(sales_musd) AS v FROM mrts_sales
  WHERE naics_code = '722' AND NOT seasonally_adjusted AND year(month) IN (2023, 2024)
  GROUP BY 1),
prices AS (
  SELECT year(month) AS yr, avg(value) AS v FROM bls_values
  WHERE series_id = 'CUUR0000SEFV' AND year(month) IN (2023, 2024)
  GROUP BY 1)
SELECT 100 * ((SELECT v FROM sales WHERE yr = 2024) / (SELECT v FROM sales WHERE yr = 2023) - 1)
     - 100 * ((SELECT v FROM prices WHERE yr = 2024) / (SELECT v FROM prices WHERE yr = 2023) - 1);
