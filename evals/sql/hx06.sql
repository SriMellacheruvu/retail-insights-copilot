-- Real grocery store sales growth, Jan-Aug 2026 vs Jan-Aug 2025: NSA year-to-date sales growth
-- minus growth in the average food-at-home CPI over the same months
WITH sales AS (
  SELECT year(month) AS yr, sum(sales_musd) AS v FROM mrts_sales
  WHERE naics_code = '4451' AND NOT seasonally_adjusted AND month(month) <= 8
    AND year(month) IN (2025, 2026)
  GROUP BY 1),
prices AS (
  SELECT year(month) AS yr, avg(value) AS v FROM bls_values
  WHERE series_id = 'CUUR0000SAF11' AND month(month) <= 8 AND year(month) IN (2025, 2026)
  GROUP BY 1)
SELECT 100 * ((SELECT v FROM sales WHERE yr = 2026) / (SELECT v FROM sales WHERE yr = 2025) - 1)
     - 100 * ((SELECT v FROM prices WHERE yr = 2026) / (SELECT v FROM prices WHERE yr = 2025) - 1);
