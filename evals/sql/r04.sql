-- Total retail and food services sales in calendar 2025 (sum of 12 NSA months)
SELECT sum(sales_musd) FROM mrts_sales
WHERE naics_code IS NULL AND kind_of_business = 'Retail and food services sales, total'
  AND NOT seasonally_adjusted AND year(month) = 2025
HAVING count(*) = 12;
