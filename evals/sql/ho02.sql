-- Months of 2024 where SA grocery store sales rose from the prior month (Dec 2023 -> Jan counts)
WITH t AS (
  SELECT month, sales_musd - lag(sales_musd) OVER (ORDER BY month) AS diff
  FROM mrts_sales
  WHERE naics_code = '4451' AND seasonally_adjusted
    AND month BETWEEN DATE '2023-12-01' AND DATE '2024-12-01')
SELECT count(*) FROM t WHERE year(month) = 2024 AND diff > 0;
