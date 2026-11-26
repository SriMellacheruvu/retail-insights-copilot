-- Dairy CPI, YoY % change, August 2026 (NSA)
SELECT 100 * (cur.value / prev.value - 1)
FROM bls_values cur JOIN bls_values prev
  ON prev.series_id = cur.series_id AND prev.month = DATE '2025-08-01'
WHERE cur.series_id = 'CUUR0000SEFJ' AND cur.month = DATE '2026-08-01';
