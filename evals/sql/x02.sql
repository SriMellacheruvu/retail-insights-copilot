-- Real total retail and food services growth, September 2026: NSA sales YoY % minus all-items CPI YoY %
WITH sales AS (
  SELECT 100 * (cur.sales_musd / prev.sales_musd - 1) AS pct
  FROM mrts_sales cur JOIN mrts_sales prev
    ON prev.kind_of_business = cur.kind_of_business AND prev.seasonally_adjusted = cur.seasonally_adjusted
   AND prev.month = DATE '2025-09-01'
  WHERE cur.naics_code IS NULL AND cur.kind_of_business = 'Retail and food services sales, total' AND cur.seasonally_adjusted = FALSE AND cur.month = DATE '2026-09-01'),
prices AS (
  SELECT 100 * (cur.value / prev.value - 1) AS pct
  FROM bls_values cur JOIN bls_values prev
    ON prev.series_id = cur.series_id AND prev.month = DATE '2025-09-01'
  WHERE cur.series_id = 'CUUR0000SA0' AND cur.month = DATE '2026-09-01')
SELECT sales.pct - prices.pct FROM sales, prices;
