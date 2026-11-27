-- Annual average headline inflation, 2024: annual average CPI-U 2024 vs 2023 (NSA)
WITH avg_idx AS (
  SELECT year(month) AS yr, avg(value) AS idx FROM bls_values
  WHERE series_id = 'CUUR0000SA0' AND year(month) IN (2023, 2024)
  GROUP BY 1 HAVING count(*) = 12)
SELECT 100 * (cur.idx / prev.idx - 1)
FROM avg_idx cur JOIN avg_idx prev ON prev.yr = 2023 WHERE cur.yr = 2024;
