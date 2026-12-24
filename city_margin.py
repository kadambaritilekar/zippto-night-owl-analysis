import duckdb
import numpy as np
con = duckdb.connect()
df = con.execute('SELECT * FROM read_parquet("data/orders_clean.parquet")').fetchdf()
since_launch = df[df['since_launch']==1]
night = since_launch[since_launch['is_night']==1]

# Merge city_clean
night = night.merge(df[['order_id', 'city_clean']], on='order_id', how='left')

rider_df = con.execute('SELECT * FROM read_csv_auto("raw_data/cost_rider_by_hour.csv")').fetchdf()
rider_map = dict(zip(rider_df['hour'], rider_df['rider_cost_per_order']))
night['rider_cost'] = night['order_hour'].map(rider_map)
night['net_revenue'] = 0.22 * (night['gmv'] - night['discount']) + night['delivery_fee']
night['contribution_margin'] = night['net_revenue'] - night['rider_cost'] - 7.0 - 8.33

print('Night contribution margin by city_clean:')
city_margins = night.groupby('city_clean')['contribution_margin'].mean()
for c in city_margins.index:
    city_night = night[night['city_clean']==c]
    neg = (city_night['contribution_margin'] < 0).sum()
    print('  ' + c + ': avg=' + str(round(city_margins[c],2)) + ' INR, orders with negative CM: ' + str(neg) + '/' + str(len(city_night)))

print()
print('Most negative single order by city:')
for c in night['city_clean'].unique():
    city_night = night[night['city_clean']==c]
    if city_night['contribution_margin'].min() < 0:
        most_neg = city_night['contribution_margin'].min()
        print('  ' + c + ': ' + str(round(most_neg,2)) + ' INR')

print()
print('Cities ranked by most negative margin (worst first):')
sorted_cities = night.groupby('city_clean')['contribution_margin'].min().sort_values()
for c, m in sorted_cities.items():
    print('  ' + c + ': ' + str(round(m,2)) + ' INR')