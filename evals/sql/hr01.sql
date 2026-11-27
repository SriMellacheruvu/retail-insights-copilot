-- Latest YoY growth, grocery stores: latest NSA month (2026-09, preliminary) vs a year earlier
WITH latest AS (
  SELECT max(month) AS m FROM mrts_sales
  WHERE naics_code = '4451' AND NOT seasonally_adjusted AND sales_musd IS NOT NULL)
SELECT 100 * (cur.sales_musd / prev.sales_musd - 1)
FROM latest, mrts_sales cur JOIN mrts_sales prev
  ON prev.naics_code = cur.naics_code AND prev.seasonally_adjusted = cur.seasonally_adjusted
 AND prev.month = cur.month - INTERVAL 12 MONTH
WHERE cur.naics_code = '4451' AND NOT cur.seasonally_adjusted AND cur.month = latest.m;
