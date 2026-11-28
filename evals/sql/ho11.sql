-- Real YoY growth, food services and drinking places, July 2026: NSA sales YoY minus SEFV YoY
WITH sales AS (
  SELECT 100 * (cur.sales_musd / prev.sales_musd - 1) AS pct
  FROM mrts_sales cur JOIN mrts_sales prev
    ON prev.naics_code = cur.naics_code AND prev.seasonally_adjusted = cur.seasonally_adjusted
   AND prev.month = DATE '2025-07-01'
  WHERE cur.naics_code = '722' AND NOT cur.seasonally_adjusted AND cur.month = DATE '2026-07-01'),
prices AS (
  SELECT 100 * (cur.value / prev.value - 1) AS pct
  FROM bls_values cur JOIN bls_values prev
    ON prev.series_id = cur.series_id AND prev.month = DATE '2025-07-01'
  WHERE cur.series_id = 'CUUR0000SEFV' AND cur.month = DATE '2026-07-01')
SELECT sales.pct - prices.pct FROM sales, prices;
