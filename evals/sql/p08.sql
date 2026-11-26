-- Ground beef average price, % change from January 2020 to September 2026
SELECT 100 * (cur.value / prev.value - 1)
FROM bls_values cur JOIN bls_values prev
  ON prev.series_id = cur.series_id AND prev.month = DATE '2020-01-01'
WHERE cur.series_id = 'APU0000703112' AND cur.month = DATE '2026-09-01';
