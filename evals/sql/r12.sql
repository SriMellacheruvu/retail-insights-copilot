-- Average monthly grocery store sales, January-August 2026 (SA, millions of dollars)
SELECT avg(sales_musd) FROM mrts_sales
WHERE naics_code = '4451' AND seasonally_adjusted
  AND month BETWEEN DATE '2026-01-01' AND DATE '2026-08-01'
HAVING count(*) = 8;
