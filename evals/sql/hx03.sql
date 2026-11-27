-- Weakest annual real growth of grocery store sales, 2011-2024: annual NSA sales growth minus
-- annual-average food-at-home CPI growth. 2025 is excluded because BLS skipped October 2025.
WITH sales AS (
  SELECT year(month) AS yr, sum(sales_musd) AS v FROM mrts_sales
  WHERE naics_code = '4451' AND NOT seasonally_adjusted AND year(month) BETWEEN 2010 AND 2024
  GROUP BY 1),
prices AS (
  SELECT year(month) AS yr, avg(value) AS v FROM bls_values
  WHERE series_id = 'CUUR0000SAF11' AND year(month) BETWEEN 2010 AND 2024
  GROUP BY 1),
growth AS (
  SELECT s.yr, 100 * (s.v / sp.v - 1) - 100 * (p.v / pp.v - 1) AS real_pct
  FROM sales s JOIN sales sp ON sp.yr = s.yr - 1
  JOIN prices p ON p.yr = s.yr JOIN prices pp ON pp.yr = s.yr - 1)
SELECT min(real_pct) FROM growth;
