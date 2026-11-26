# Data sources

All data is public U.S. government data. `make ingest` downloads it into `data/raw/` and builds
`data/retail.duckdb`. Neither is committed. Reruns reuse the raw files, so they give the same
database; `uv run python -m ingest.run --refresh` downloads the latest release.

The exact files used are recorded in the `data_vintage` table (URL, download time, SHA-256,
latest month). Its contents go into trace metadata as `data_vintage`.

## Census Monthly Retail Trade (MRTS)

- **What:** Estimated monthly sales of U.S. retail and food services by kind of business
  (NAICS), in millions of dollars, not adjusted and seasonally adjusted, January 1992 to the
  latest month.
- **File:** <https://www.census.gov/retail/mrts/www/mrtssales92-present.xlsx>, one sheet per
  year.
- **Why the workbook and not the API:** the Census time-series API now requires a key. The
  workbook holds the same published estimates and needs no key.
- **Table:** `mrts_sales`. One row per NAICS code, kind of business, adjustment and month.
  Aggregate rows such as "Retail and food services sales, total" have a `NULL` `naics_code`.
- **Markers:** `(S)` means the estimate did not meet publication standards, and `(NA)` means
  not available. Both are stored as `sales_musd = NULL` with the marker in `flag`.
  `is_preliminary` marks the latest month, labelled `(p)`, which Census revises the following
  month.
- **Watch out:** filter by `naics_code`, not the label. Labels vary between the not-adjusted
  and adjusted sections; for example, NAICS 4453 is "Beer, wine, and liquor stores" in one and
  "Beer, wine and liquor stores" in the other. "Department stores" appears under two codes
  (`4522` and `45221`). Comma lists of codes are stored without spaces, such as `4411,4412`.
  Many detailed kinds of business are published not adjusted only. The `CY CUM`, `PY CUM` and `TOTAL` columns are
  not loaded; compute those with SQL.

## BLS Consumer Price Index and average prices

- **What:** CPI-U, U.S. city average (index 1982-84 = 100), and average retail prices for a
  few staple items, monthly from January 2010.
- **API:** <https://api.bls.gov/publicAPI/v1/timeseries/data/> with no key (25 series and 10
  years per request, 25 requests per day). If `BLS_API_KEY` is set, v2 is used instead. Ingest
  makes 2 requests and caches the responses as `data/raw/bls_<start>_<end>.json`.
- **Tables:** `bls_series` (catalog: title, `measure` of `cpi` or `avg_price`, unit,
  seasonal adjustment) and `bls_values` (one row per series and month). The catalog is
  `SERIES` in `ingest/bls.py`.

| Series ID | Title | Measure | SA |
|---|---|---|---|
| CUUR0000SA0 / CUSR0000SA0 | All items | CPI | no / yes |
| CUUR0000SAF1 | Food | CPI | no |
| CUUR0000SAF11 / CUSR0000SAF11 | Food at home | CPI | no / yes |
| CUUR0000SEFV | Food away from home | CPI | no |
| CUUR0000SAF111 | Cereals and bakery products | CPI | no |
| CUUR0000SAF112 | Meats, poultry, fish, and eggs | CPI | no |
| CUUR0000SEFJ | Dairy and related products | CPI | no |
| CUUR0000SAF113 | Fruits and vegetables | CPI | no |
| CUUR0000SAF114 | Nonalcoholic beverages | CPI | no |
| CUUR0000SAF115 | Other food at home | CPI | no |
| APU0000708111 | Eggs, grade A, large ($/dozen) | Avg price | no |
| APU0000709112 | Milk, whole ($/gallon) | Avg price | no |
| APU0000702111 | Bread, white, pan ($/lb) | Avg price | no |
| APU0000703112 | Ground beef, 100% beef ($/lb) | Avg price | no |
| APU0000711211 | Bananas ($/lb) | Avg price | no |
| APU0000706111 | Chicken, fresh, whole ($/lb) | Avg price | no |
| APU0000717311 | Coffee, 100%, ground roast ($/lb) | Avg price | no |
| APU000074714 | Gasoline, unleaded regular ($/gallon) | Avg price | no |

- **Known gaps:** BLS did not publish October 2025 for any of these series, so that month is
  missing. A year-over-year change for October 2026 cannot be computed, and eval questions
  must not assume it can. Coffee is also missing several months in 2018-2019. Some average
  price series miss single months, such as ground beef in 2012-10 and chicken in 2020-05.
  Annual averages (period `M13`) are not loaded.

## Data-quality checks

`ingest/checks.py` runs after every load and fails the ingest on any problem:
- Row counts.
- Unique keys.
- Every MRTS row has either a value or a flag, never both and never neither.
- Values are positive.
- The headline MRTS total has no missing months.
- Every BLS series in the catalog has data.

## Terms

Census and BLS data are U.S. government works in the public domain. Cite the source agency
when publishing results.
