# Fictional European FMCG portfolio — 1,000 SKU stress-test

All data are **synthetic** and do not represent Unilever, PepsiCo or any other real company.
This fixture mimics the *diversity and complexity* of European fast-moving consumer goods.

## Network and demand

| Dimension | Generated volume |
|---|---:|
| Markets | 40 European markets |
| Manufacturing sites | 60 |
| Distribution centers | 70 |
| SKUs | 1,000 |
| Distinct product categories | 7 |
| Product families | 14 illustrative families |
| BOM components | 24 |
| Planning periods | 13 weeks |
| Customer segments | 2 |
| Weekly demand records | 1,040,000 |

The product mix includes personal care (shampoo, soap, deodorant), home care
(detergents, cleaners, dishwashing), foods (sauces, soups, dressings), ice
cream, nutrition, beauty (skin/hair care), and tea. Family assignments and
BOM consumption are simplified synthetic approximations.

## Data interfaces

The 16 CSV files share the same normalized interface contract as the smaller
`enterprise_europe/` dataset: market, product, plant, DC and component masters;
BOM; calendar and plant calendars; manufacturing capability and component
supply; initial aged inventory; inbound/outbound lanes; customer segments;
weekly demand; and disruption scenarios.

Join keys: `market_id`, `sku_id`, `plant_id`, `dc_id`, `component_id`, `week`,
and `segment_id`. See CSV header row for precise source fields. Country and
currency entries are representative labels, not verified commercial master
data. Quantities and costs are illustrative and may not balance globally.

## Generation and verification

```bash
cd backend
python generate_enterprise_csv.py --out ../data/enterprise_fmcg_1000 --seed 20261201 --weeks 13 --skus 1000 --plants 60 --dcs 70 --portfolio diversified
python test_fmcg1000_dataset.py
```

To create a full-year 52-week fixture, switch `--weeks 52` and use a different
output path. That produces 4,160,000 weekly demand rows and is much larger.

**Boundary:** CSV staging does not imply this 1,000-SKU dataset is solved by
the current compact LP. Production-grade ingestion, sparse large-scale model
construction, feasibility checking and asynchronous job execution remain
further engineering work.
