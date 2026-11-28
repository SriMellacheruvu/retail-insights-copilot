-- Lowest monthly YoY headline inflation (CPI-U all items, NSA) during 2023
SELECT min(100 * (cur.value / prev.value - 1))
FROM bls_values cur JOIN bls_values prev
  ON prev.series_id = cur.series_id AND prev.month = cur.month - INTERVAL 12 MONTH
WHERE cur.series_id = 'CUUR0000SA0' AND year(cur.month) = 2023;
