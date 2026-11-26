-- Annual % change, food services and drinking places (NAICS 722), 2025 vs 2024 (NSA sums)
WITH yearly AS (
  SELECT year(month) AS yr, sum(sales_musd) AS total, count(*) AS n
  FROM mrts_sales WHERE naics_code = '722' AND NOT seasonally_adjusted
  GROUP BY 1)
SELECT 100 * (c.total / p.total - 1)
FROM yearly c JOIN yearly p ON p.yr = c.yr - 1
WHERE c.yr = 2025 AND c.n = 12 AND p.n = 12;
