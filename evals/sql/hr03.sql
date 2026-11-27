-- Months of 2025 where SA total retail and food services sales fell from the prior month
WITH t AS (
  SELECT month, sales_musd - lag(sales_musd) OVER (ORDER BY month) AS diff
  FROM mrts_sales
  WHERE naics_code IS NULL AND kind_of_business = 'Retail and food services sales, total'
    AND seasonally_adjusted AND month BETWEEN DATE '2024-12-01' AND DATE '2025-12-01')
SELECT count(*) FROM t WHERE year(month) = 2025 AND diff < 0;
