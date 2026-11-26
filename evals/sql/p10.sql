-- Food at home CPI, MoM % change, October 2026 (SA)
SELECT 100 * (cur.value / prev.value - 1)
FROM bls_values cur JOIN bls_values prev
  ON prev.series_id = cur.series_id AND prev.month = DATE '2026-09-01'
WHERE cur.series_id = 'CUSR0000SAF11' AND cur.month = DATE '2026-10-01';
