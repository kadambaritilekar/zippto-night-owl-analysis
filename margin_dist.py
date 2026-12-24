import duckdb
import numpy as np
con = duckdb.connect()
df = con.execute('SELECT * FROM read_parquet("data/orders_clean.parquet")').fetchdf()
since_launch = df[df['since_launch']==1]
night = since_launch[since_launch['is_night']==1]

print('Night order GMV stats:')
print('Min:', night['gmv'].min())
print('Max:', night['gmv'].max())
print('Mean:', night['gmv'].mean())
print('Median:', night['gmv'].median())
print('25th pct:', night['gmv'].quantile(0.25))
print('75th pct:', night['gmv'].quantile(0.75))
print('1st pct:', night['gmv'].quantile(0.01))
print('99th pct:', night['gmv'].quantile(0.99))

low = night[night['gmv'] < 100]
print('Night orders with GMV < 100:', len(low))
if len(low) > 0:
    print(low[['order_id','gmv','city_clean','discount','delivery_fee']].head(10))

# Rider map
rider_df = con.execute('SELECT * FROM read_csv_auto("raw_data/cost_rider_by_hour.csv")').fetchdf()
rider_map = dict(zip(rider_df['hour'], rider_df['rider_cost_per_order']))
night['rider_cost'] = night['order_hour'].map(rider_map)
night['net_revenue'] = 0.22 * (night['gmv'] - night['discount']) + night['delivery_fee']
night['contribution_margin'] = night['net_revenue'] - night['rider_cost'] - 7.0 - 8.33

print('Contribution margin stats for night orders:')
print('Min CM:', night['contribution_margin'].min())
print('Max CM:', night['contribution_margin'].max())
print('Mean CM:', night['contribution_margin'].mean())

neg_cm = night[night['contribution_margin'] < 0]
print('Night orders with NEGATIVE contribution margin:', len(neg_cm))
if len(neg_cm) > 0:
    print(neg_cm[['order_id','gmv','city_clean','contribution_margin']].head(10))
    print('Their AOV:', neg_cm['gmv'].mean())
    print('Their net revenue:', neg_cm['net_revenue'].mean())
    print('Their rider cost:', neg_cm['rider_cost'].mean())