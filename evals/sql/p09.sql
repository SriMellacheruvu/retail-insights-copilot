-- Average price of regular unleaded gasoline, October 2026 (dollars per gallon)
SELECT value FROM bls_values WHERE series_id = 'APU000074714' AND month = DATE '2026-10-01';
