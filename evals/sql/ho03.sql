-- Highest NSA monthly nonstore retailer (454) sales in 2025
SELECT max(sales_musd) FROM mrts_sales
WHERE naics_code = '454' AND NOT seasonally_adjusted AND year(month) = 2025;
