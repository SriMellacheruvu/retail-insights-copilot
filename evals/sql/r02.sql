-- YoY % change, total retail and food services, September 2026 vs September 2025 (NSA)
SELECT 100 * (cur.sales_musd / prev.sales_musd - 1)
FROM mrts_sales cur JOIN mrts_sales prev
  ON prev.kind_of_business = cur.kind_of_business
 AND prev.seasonally_adjusted = cur.seasonally_adjusted
 AND prev.month = DATE '2025-09-01'
WHERE cur.naics_code IS NULL AND cur.kind_of_business = 'Retail and food services sales, total'
  AND NOT cur.seasonally_adjusted AND cur.month = DATE '2026-09-01';
