-- MoM % change, total retail and food services, August 2026 vs July 2026 (SA)
SELECT 100 * (cur.sales_musd / prev.sales_musd - 1)
FROM mrts_sales cur JOIN mrts_sales prev
  ON prev.kind_of_business = cur.kind_of_business
 AND prev.seasonally_adjusted = cur.seasonally_adjusted
 AND prev.month = DATE '2026-07-01'
WHERE cur.naics_code IS NULL AND cur.kind_of_business = 'Retail and food services sales, total'
  AND cur.seasonally_adjusted AND cur.month = DATE '2026-08-01';
