-- Fastest-growing 3-digit retail subsector (441-454), 2025 vs 2024 annual NSA sales
WITH annual AS (
  SELECT naics_code, year(month) AS yr, sum(sales_musd) AS sales
  FROM mrts_sales
  WHERE NOT seasonally_adjusted AND length(naics_code) = 3 AND naics_code BETWEEN '441' AND '454'
    AND year(month) IN (2024, 2025)
  GROUP BY ALL HAVING count(sales_musd) = 12)
SELECT max(100 * (cur.sales / prev.sales - 1))
FROM annual cur JOIN annual prev ON prev.naics_code = cur.naics_code AND prev.yr = 2024
WHERE cur.yr = 2025;
