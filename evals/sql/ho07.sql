-- White bread average price, 12-month % change for the latest month that has a year-earlier price
SELECT 100 * (cur.value / prev.value - 1)
FROM bls_values cur JOIN bls_values prev
  ON prev.series_id = cur.series_id AND prev.month = cur.month - INTERVAL 12 MONTH
WHERE cur.series_id = 'APU0000702111' ORDER BY cur.month DESC LIMIT 1;
