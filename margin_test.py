import duckdb
import numpy as np
con = duckdb.connect()
df = con.execute('SELECT * FROM read_parquet("data/orders_clean.parquet")').fetchdf()
since_launch = df[df['since_launch']==1]
rider_df = con.execute('SELECT * FROM read_csv_auto("raw_data/cost_rider_by_hour.csv")').fetchdf()
rider_map = dict(zip(rider_df['hour'], rider_df['rider_cost_per_order']))
since_launch['rider_cost'] = since_launch['order_hour'].map(rider_map)
since_launch['net_revenue'] = 0.22 * (since_launch['gmv'] - since_launch['discount']) + since_launch['delivery_fee']

# Margin WITHOUT night store cost
margin_no_ns = since_launch['net_revenue'] - since_launch['rider_cost'] - 7.0
since_launch['margin_no_ns'] = margin_no_ns

# Night margin by city WITHOUT night store cost
night_only = since_launch[since_launch['is_night']==1]
print('Night margin BY CITY (WITHOUT night store cost):')
city_margins = night_only.groupby('city_clean')['margin_no_ns'].mean().sort_values()
for c, m in city_margins.items():
    print(f'  {c}: {m:.2f} INR')

# Day margin by city WITHOUT night store cost
day_only = since_launch[since_launch['is_night']==0]
print('\nDay margin BY CITY (WITHOUT night store cost):')
city_margins_day = day_only.groupby('city_clean')['margin_no_ns'].mean().sort_values(ascending=False)
for c, m in city_margins_day.items():
    print(f'  {c}: {m:.2f} INR')

# Now WITH night store cost (8.33 per night order)
print('\nNight margin BY CITY (WITH night store cost of 8.33 INR):')
night_margin_ns = night_only['net_revenue'] - night_only['rider_cost'] - 7.0 - 8.33
for c, m in night_only.groupby('city_clean')['margin_no_ns'].mean().items():
    print(f'  {c}: {m:.2f} INR (with NS cost subtracted)')