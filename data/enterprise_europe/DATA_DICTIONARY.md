# Synthetic Europe CSV data dictionary

All files use UTF-8, comma-separated headers and one record per detail key.
`week` means ISO-like sequential planning week 1–52 starting 2027-01-04.
Numerical quantities are illustrative **cases** or component consumption units;
all cost fields are modeled EUR, including non-euro markets. All identifiers
are artificial and carry no real corporate location/customer information.

| File | Record grain | Reference keys / meaning |
|---|---|---|
| `markets.csv` | market | `market_id`, country, region, currency indicator, tier |
| `plants.csv` | plant | `plant_id`, country, nominal weekly capacity |
| `distribution_centers.csv` | DC | `dc_id`, country, storage/handling capacity |
| `skus.csv` | SKU | `sku_id`, category, family, shelf life, pack factor, labor per case |
| `components.csv` | BOM component | `component_id`, hypothetical component cost |
| `bom.csv` | SKU × component | `sku_id`, `component_id`, usage per case |
| `calendar.csv` | week | season multiplier and season label |
| `customer_segments.csv` | segment | priority and target fill rate |
| `plant_calendar.csv` | plant × week | labor hours and capacity factor |
| `plant_sku_capability.csv` | allowed plant × SKU | output and minimum batch limits |
| `component_supply.csv` | plant × component × week | material quantity supplied |
| `opening_inventory.csv` | DC × SKU × age snapshot | quantity, reserved and safety units |
| `inbound_lanes.csv` | plant → DC lane | lead weeks, capacity, transport cost, truck size |
| `outbound_lanes.csv` | DC → market lane | lead weeks, capacity, variable/fixed cost |
| `weekly_demand.csv` | market × SKU × week × segment | forecast cases, promotion, selling price |
| `disruptions.csv` | scenario shock | event type, target, week range, multiplier |

Use `manifest.json` to verify the size and seed. Do not infer actual PepsiCo
footprint, forecasts, sales or prices from this exercise. For enterprise
planning, validate the data against operational master data and ensure that
currency, cases, unit conversions and transit timing match each integration.
