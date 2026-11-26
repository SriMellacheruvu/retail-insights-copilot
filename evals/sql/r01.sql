-- Seasonally adjusted grocery store sales, August 2026 (millions of dollars)
SELECT sales_musd FROM mrts_sales
WHERE naics_code = '4451' AND seasonally_adjusted AND month = DATE '2026-08-01';
