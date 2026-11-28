-- Real growth, total retail and food services, 2023 vs 2022: annual NSA sales growth minus
-- annual-average headline CPI-U growth
WITH sales AS (
  SELECT year(month) AS yr, sum(sales_musd) AS v FROM mrts_sales
  WHERE naics_code IS NULL AND kind_of_business = 'Retail and food services sales, total'
    AND NOT seasonally_adjusted AND year(month) IN (2022, 2023)
  GROUP BY 1),
prices AS (
  SELECT year(month) AS yr, avg(value) AS v FROM bls_values
  WHERE series_id = 'CUUR0000SA0' AND year(month) IN (2022, 2023)
  GROUP BY 1)
SELECT 100 * ((SELECT v FROM sales WHERE yr = 2023) / (SELECT v FROM sales WHERE yr = 2022) - 1)
     - 100 * ((SELECT v FROM prices WHERE yr = 2023) / (SELECT v FROM prices WHERE yr = 2022) - 1);
