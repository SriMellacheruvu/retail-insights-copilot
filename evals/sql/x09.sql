-- Grocery store sales in constant 1982-84 dollars, August 2026: SA sales / SA food-at-home CPI * 100
SELECT 100 * s.sales_musd / v.value
FROM mrts_sales s JOIN bls_values v
  ON v.series_id = 'CUSR0000SAF11' AND v.month = s.month
WHERE s.naics_code = '4451' AND s.seasonally_adjusted AND s.month = DATE '2026-08-01';
