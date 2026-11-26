-- Average price of a dozen grade A large eggs, October 2026 (dollars)
SELECT value FROM bls_values WHERE series_id = 'APU0000708111' AND month = DATE '2026-10-01';
