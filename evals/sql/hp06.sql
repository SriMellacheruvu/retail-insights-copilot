-- Cumulative all-items CPI-U change, January 2020 to the latest month (October 2026), NSA
SELECT 100 * (cur.value / prev.value - 1)
FROM bls_values cur JOIN bls_values prev
  ON prev.series_id = cur.series_id AND prev.month = DATE '2020-01-01'
WHERE cur.series_id = 'CUUR0000SA0'
  AND cur.month = (SELECT max(month) FROM bls_values WHERE series_id = 'CUUR0000SA0');
