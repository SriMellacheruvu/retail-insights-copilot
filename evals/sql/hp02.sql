-- Highest YoY inflation among the food-at-home groups, September 2026 (NSA)
SELECT max(100 * (cur.value / prev.value - 1))
FROM bls_values cur JOIN bls_values prev
  ON prev.series_id = cur.series_id AND prev.month = DATE '2025-09-01'
WHERE cur.month = DATE '2026-09-01'
  AND cur.series_id IN ('CUUR0000SAF111', 'CUUR0000SAF112', 'CUUR0000SEFJ',
                        'CUUR0000SAF113', 'CUUR0000SAF114', 'CUUR0000SAF115');
