-- YoY % change, warehouse clubs and supercenters (NAICS 452311), August 2026 (NSA)
SELECT 100 * (cur.sales_musd / prev.sales_musd - 1)
FROM mrts_sales cur JOIN mrts_sales prev
  ON prev.naics_code = cur.naics_code AND prev.seasonally_adjusted = cur.seasonally_adjusted
 AND prev.month = DATE '2025-08-01'
WHERE cur.naics_code = '452311' AND NOT cur.seasonally_adjusted AND cur.month = DATE '2026-08-01';
