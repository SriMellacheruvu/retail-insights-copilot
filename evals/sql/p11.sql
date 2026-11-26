-- Average price of bananas, September 2026 (dollars per pound)
SELECT value FROM bls_values WHERE series_id = 'APU0000711211' AND month = DATE '2026-09-01';
