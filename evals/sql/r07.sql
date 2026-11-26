-- MoM % change, gasoline stations (NAICS 447), September 2026 vs August 2026 (SA; Sep is preliminary)
SELECT 100 * (cur.sales_musd / prev.sales_musd - 1)
FROM mrts_sales cur JOIN mrts_sales prev
  ON prev.naics_code = cur.naics_code AND prev.seasonally_adjusted = cur.seasonally_adjusted
 AND prev.month = DATE '2026-08-01'
WHERE cur.naics_code = '447' AND cur.seasonally_adjusted AND cur.month = DATE '2026-09-01';
