-- Grocery stores' share (%) of total retail and food services, August 2026 (SA)
SELECT 100 * g.sales_musd / t.sales_musd
FROM mrts_sales g JOIN mrts_sales t
  ON t.month = g.month AND t.seasonally_adjusted = g.seasonally_adjusted
 AND t.naics_code IS NULL AND t.kind_of_business = 'Retail and food services sales, total'
WHERE g.naics_code = '4451' AND g.seasonally_adjusted AND g.month = DATE '2026-08-01';
