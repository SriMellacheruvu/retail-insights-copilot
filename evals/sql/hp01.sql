-- Latest headline inflation: latest month with a YoY comparison. October 2026 has none
-- (BLS skipped October 2025), so this resolves to September 2026.
WITH yoy AS (
  SELECT cur.month, 100 * (cur.value / prev.value - 1) AS pct
  FROM bls_values cur JOIN bls_values prev
    ON prev.series_id = cur.series_id AND prev.month = cur.month - INTERVAL 12 MONTH
  WHERE cur.series_id = 'CUUR0000SA0')
SELECT pct FROM yoy ORDER BY month DESC LIMIT 1;
