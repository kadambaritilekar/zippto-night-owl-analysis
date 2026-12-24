import duckdb
import numpy as np
con = duckdb.connect()
df = con.execute('SELECT * FROM read_parquet("data/orders_clean.parquet")').fetchdf()
print('city_clean value counts:')
print(df['city_clean'].value_counts())
print()
since_launch = df[df['since_launch']==1]
print('Night orders by city_clean:')
night = since_launch[since_launch['is_night']==1]
print(night.groupby('city_clean')['order_id'].count().sort_values(ascending=False))
print()
print('Net GMV by city_clean (since launch, ranked):')
print(since_launch.groupby('city_clean')['net_gmv'].sum().sort_values(ascending=False))
print()
# Contribution margin by city_clean (night only)
rider_df = con.execute('SELECT * FROM read_csv_auto("raw_data/cost_rider_by_hour.csv")').fetchdf()
rider_map = dict(zip(rider_df['hour'], rider_df['rider_cost_per_order']))
night_store_cost_per_night = 2300.0
stores_df = con.execute('SELECT * FROM read_csv_auto("raw_data/stores.csv")').fetchdf()
night_enabled_count = len(stores_df[stores_df['night_enabled'] == True])
print(f'Night-enabled stores: {night_enabled_count}')
unique_store_nights = len(since_launch[since_launch['is_night']==1].groupby(['store_id', 'order_date']))
total_night_orders = len(since_launch[since_launch['is_night']==1])
night_store_cost_per_order = (night_store_cost_per_night * night_enabled_count * 8) / total_night_orders if total_night_orders > 0 else 0
print(f'Night store cost per order: {night_store_cost_per_order:.2f}')
since_launch['rider_cost'] = since_launch['order_hour'].map(rider_map)
since_launch['net_revenue'] = 0.22 * (since_launch['gmv'] - since_launch['discount']) + since_launch['delivery_fee']
since_launch['contribution_margin'] = since_launch['net_revenue'] - since_launch['rider_cost'] - 7.0 - np.where(since_launch['is_night']==1, night_store_cost_per_order, 0)
print('Night contribution margin by city_clean:')
print(since_launch[since_launch['is_night']==1].groupby('city_clean')['contribution_margin'].mean().sort_values())