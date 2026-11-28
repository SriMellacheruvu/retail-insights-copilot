-- Latest MoM % change, SA building materials and garden dealers (444): latest SA month vs prior
WITH t AS (
  SELECT month, 100 * (sales_musd / lag(sales_musd) OVER (ORDER BY month) - 1) AS pct
  FROM mrts_sales WHERE naics_code = '444' AND seasonally_adjusted AND sales_musd IS NOT NULL)
SELECT pct FROM t ORDER BY month DESC LIMIT 1;
