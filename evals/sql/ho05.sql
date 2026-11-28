-- Food services and drinking places (722) share of 2025 total retail and food services, NSA annual
SELECT 100 * (SELECT sum(sales_musd) FROM mrts_sales
              WHERE naics_code = '722' AND NOT seasonally_adjusted AND year(month) = 2025)
           / (SELECT sum(sales_musd) FROM mrts_sales
              WHERE naics_code IS NULL AND kind_of_business = 'Retail and food services sales, total'
                AND NOT seasonally_adjusted AND year(month) = 2025);
