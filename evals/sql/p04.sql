-- Change in the average egg price in dollars, October 2024 to October 2026
SELECT cur.value - prev.value
FROM bls_values cur JOIN bls_values prev
  ON prev.series_id = cur.series_id AND prev.month = DATE '2024-10-01'
WHERE cur.series_id = 'APU0000708111' AND cur.month = DATE '2026-10-01';
