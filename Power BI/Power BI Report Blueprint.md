Power BI Report Blueprint

Data import:
- Data/curated/retail_sales_curated.csv as fact_retail_sales
- Data/curated/product_dim_clean.csv as dim_product
- Optional aggregate CSVs from Data/aggregates for reconciliation

Relationships:
- fact_retail_sales[product_id] many-to-one dim_product[product_id]
- Create dim_date using CALENDAR(MIN(fact_retail_sales[order_date]), MAX(fact_retail_sales[order_date]))
- Relate fact_retail_sales[order_date] many-to-one dim_date[Date]

Pages:
1. Executive Overview: KPI cards for Total Revenue, Transactions, Units Sold, AOV; line chart by month; bar charts by category and city.
2. Revenue Analysis: gross vs net revenue, discount amount, discount rate, monthly trend, payment status.
3. Product Performance: top products by revenue and units, category drilldown, AOV by product.
4. Regional Insights: revenue by city, channel split, payment method by city.

Recommended slicers:
- Date range
- Category
- City
- Purchase location
- Payment status
- Payment method

Dashboard screenshot:
- retail_dashboard_screenshot.png provides a visual reference for the requested Power BI dashboard.
