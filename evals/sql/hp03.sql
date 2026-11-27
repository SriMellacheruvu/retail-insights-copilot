-- Months of 2024 where the average egg price fell from the prior month (Dec 2023 -> Jan 2024 counts)
WITH t AS (
  SELECT month, value - lag(value) OVER (ORDER BY month) AS diff
  FROM bls_values
  WHERE series_id = 'APU0000708111' AND month BETWEEN DATE '2023-12-01' AND DATE '2024-12-01')
SELECT count(*) FROM t WHERE year(month) = 2024 AND diff < 0;
