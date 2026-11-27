-- Highest monthly average price of a dozen eggs in the data (2010 onward)
SELECT max(value) FROM bls_values WHERE series_id = 'APU0000708111';
