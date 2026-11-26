-- Highest single-month total retail and food services sales in 2025 (NSA, millions of dollars)
SELECT max(sales_musd) FROM mrts_sales
WHERE naics_code IS NULL AND kind_of_business = 'Retail and food services sales, total'
  AND NOT seasonally_adjusted AND year(month) = 2025;
