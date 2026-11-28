-- Latest average price of a whole fresh chicken, dollars per pound
SELECT value FROM bls_values WHERE series_id = 'APU0000706111' ORDER BY month DESC LIMIT 1;
