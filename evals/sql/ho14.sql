-- Latest month both sources cover (2026-09): nonstore retailer (454) NSA sales YoY minus
-- headline CPI-U YoY, percentage points
WITH sales AS (
  SELECT 100 * (cur.sales_musd / prev.sales_musd - 1) AS pct
  FROM mrts_sales cur JOIN mrts_sales prev
    ON prev.naics_code = cur.naics_code AND prev.seasonally_adjusted = cur.seasonally_adjusted
   AND prev.month = DATE '2025-09-01'
  WHERE cur.naics_code = '454' AND NOT cur.seasonally_adjusted AND cur.month = DATE '2026-09-01'),
prices AS (
  SELECT 100 * (cur.value / prev.value - 1) AS pct
  FROM bls_values cur JOIN bls_values prev
    ON prev.series_id = cur.series_id AND prev.month = DATE '2025-09-01'
  WHERE cur.series_id = 'CUUR0000SA0' AND cur.month = DATE '2026-09-01')
SELECT sales.pct - prices.pct FROM sales, prices;
