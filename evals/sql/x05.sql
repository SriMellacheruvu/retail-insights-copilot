-- Grocery stores, Jan 2020 to Sep 2026: SA sales % growth minus SA food-at-home CPI % growth
WITH sales AS (
  SELECT 100 * (cur.sales_musd / prev.sales_musd - 1) AS pct
  FROM mrts_sales cur JOIN mrts_sales prev
    ON prev.naics_code = cur.naics_code AND prev.seasonally_adjusted = cur.seasonally_adjusted
   AND prev.month = DATE '2020-01-01'
  WHERE cur.naics_code = '4451' AND cur.seasonally_adjusted = TRUE AND cur.month = DATE '2026-09-01'),
prices AS (
  SELECT 100 * (cur.value / prev.value - 1) AS pct
  FROM bls_values cur JOIN bls_values prev
    ON prev.series_id = cur.series_id AND prev.month = DATE '2020-01-01'
  WHERE cur.series_id = 'CUSR0000SAF11' AND cur.month = DATE '2026-09-01')
SELECT sales.pct - prices.pct FROM sales, prices;
