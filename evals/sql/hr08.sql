-- Restaurants and other eating places (7225): Jan-Aug 2026 vs Jan-Aug 2025, NSA sums
WITH ytd AS (
  SELECT year(month) AS yr, sum(sales_musd) AS sales FROM mrts_sales
  WHERE naics_code = '7225' AND NOT seasonally_adjusted AND month(month) <= 8
    AND year(month) IN (2025, 2026)
  GROUP BY 1)
SELECT 100 * (cur.sales / prev.sales - 1)
FROM ytd cur JOIN ytd prev ON prev.yr = 2025 WHERE cur.yr = 2026;
