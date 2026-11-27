-- Department stores, calendar 2025 NSA total. Census lists the same series under 4522 and
-- 45221; counting both would double it, so take one code.
SELECT sum(sales_musd) FROM mrts_sales
WHERE naics_code = '4522' AND NOT seasonally_adjusted AND year(month) = 2025;
