-- Largest one-month % drop (most negative MoM), SA total retail and food services, 2000 onward
WITH t AS (
  SELECT month, 100 * (sales_musd / lag(sales_musd) OVER (ORDER BY month) - 1) AS pct
  FROM mrts_sales
  WHERE naics_code IS NULL AND kind_of_business = 'Retail and food services sales, total'
    AND seasonally_adjusted AND month >= DATE '1999-12-01')
SELECT min(pct) FROM t WHERE month >= DATE '2000-01-01';
