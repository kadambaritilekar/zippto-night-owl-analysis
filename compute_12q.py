#!/usr/bin/env python3
import duckdb
import pandas as pd
import numpy as np

con = duckdb.connect()
df = con.execute('SELECT * FROM read_parquet("data/orders_clean.parquet")').fetchdf()
print(f"Rows: {len(df)}")

# Q1
q1 = len(df)
print(f"Q1: Total delivered orders after cleaning: {q1:,}")

# Filter since launch
since_launch = df[df['since_launch'] == 1].copy()
print(f"Since launch orders: {len(since_launch):,}")

# Q2 - Net GMV by city since launch, ranked
q2 = since_launch.groupby('city')['net_gmv'].sum().sort_values(ascending=False).reset_index()
q2['rank'] = range(1, len(q2) + 1)
print(f"\nQ2: Net GMV by city since launch (ranked):")
for _, row in q2.iterrows():
    print(f"  Rank {row['rank']}: {row['city']} - {row['net_gmv']:,.0f} INR")

# Q3 - Night share
night = int(since_launch['is_night'].sum())
q3 = night / len(since_launch) * 100
print(f"\nQ3: Night orders share since launch: {night:,} / {len(since_launch):,} = {q3:.2f}%")

# Q4 - AOV night vs day
night_aov = since_launch[since_launch['is_night'] == 1]['gmv'].mean()
day_aov = since_launch[since_launch['is_night'] == 0]['gmv'].mean()
print(f"\nQ4: AOV since launch:")
print(f"  Night orders GMV AOV: {night_aov:.2f} INR")
print(f"  Day orders GMV AOV: {day_aov:.2f} INR")

# Q5 - On-time %
night_ot = (since_launch[since_launch['is_night'] == 1]['delivered_minutes'] <= since_launch[since_launch['is_night'] == 1]['promised_minutes']).mean() * 100
day_ot = (since_launch[since_launch['is_night'] == 0]['delivered_minutes'] <= since_launch[since_launch['is_night'] == 0]['promised_minutes']).mean() * 100
print(f"\nQ5: On-time % since launch:")
print(f"  Night orders on-time: {night_ot:.2f}%")
print(f"  Day orders on-time: {day_ot:.2f}%")

# Q6 - Contribution margin
rider_df = con.execute('SELECT * FROM read_csv_auto("raw_data/cost_rider_by_hour.csv")').fetchdf()
rider_map = dict(zip(rider_df['hour'], rider_df['rider_cost_per_order']))
since_launch['rider_cost'] = since_launch['order_hour'].map(rider_map)
since_launch['net_revenue'] = 0.22 * (since_launch['gmv'] - since_launch['discount']) + since_launch['delivery_fee']
night_store_cost_per_night = 2300.0
stores_df = con.execute('SELECT * FROM read_csv_auto("raw_data/stores.csv")').fetchdf()
night_enabled_count = len(stores_df[stores_df['night_enabled'] == True])
print(f"  Night-enabled stores: {night_enabled_count}")

unique_store_nights = len(since_launch[since_launch['is_night'] == 1].groupby(['store_id', 'order_date']))
total_night_orders = len(since_launch[since_launch['is_night'] == 1])
night_store_cost_per_order = (night_store_cost_per_night * night_enabled_count * 8) / total_night_orders if total_night_orders > 0 else 0
print(f"  Night store cost per order: {night_store_cost_per_order:.2f} INR")

since_launch['contribution_margin'] = since_launch['net_revenue'] - since_launch['rider_cost'] - 7.0 - np.where(since_launch['is_night'] == 1, night_store_cost_per_order, 0)
night_margin = since_launch[since_launch['is_night'] == 1]['contribution_margin'].mean()
day_margin = since_launch[since_launch['is_night'] == 0]['contribution_margin'].mean()
print(f"\nQ6: Contribution margin per order since launch:")
print(f"  Night orders margin: {night_margin:.2f} INR")
print(f"  Day orders margin: {day_margin:.2f} INR")

# Q7 - Most negative city margin
since_launch['city_margin'] = since_launch['net_revenue'] - since_launch['rider_cost'] - 7.0 - np.where(since_launch['is_night'] == 1, night_store_cost_per_order, 0)
worst_city = since_launch[since_launch['is_night'] == 1].groupby('city')['city_margin'].mean().idxmin()
worst_margin = since_launch[since_launch['is_night'] == 1].groupby('city')['city_margin'].mean().min()
print(f"\nQ7: City with most negative night contribution margin:")
print(f"  {worst_city}: {worst_margin:.2f} INR")
city_margins = since_launch[since_launch['is_night'] == 1].groupby('city')['city_margin'].mean().sort_values()
for city, margin in city_margins.items():
    print(f"    {city}: {margin:.2f} INR")

# Q8 - Night repeat rate
night_cust_orders = since_launch[since_launch['is_night'] == 1].groupby('customer_id').size()
num_night_cust = len(night_cust_orders)
repeat_cust = (night_cust_orders >= 2).sum()
repeat_rate = repeat_cust / num_night_cust * 100
print(f"\nQ8: Night repeat rate:")
print(f"  Customers with night order: {num_night_cust:,}")
print(f"  Customers with 2+ night orders: {repeat_cust:,}")
print(f"  Repeat rate: {repeat_rate:.2f}%")

# Q9 - Refund rate
refunded_since = since_launch[since_launch['status'] == 'REFUNDED']
total_gmv_since = since_launch['gmv'].sum()
total_refunded_gmv = abs(refunded_since['gmv'].sum()) if len(refunded_since) > 0 else 0
total_refunded_gmv += since_launch['refunded_gmv'].sum()
refund_rate_overall = total_refunded_gmv / abs(total_gmv_since) * 100 if total_gmv_since != 0 else 0

night_refunded = since_launch[(since_launch['is_night'] == 1) & (since_launch['status'] == 'REFUNDED')]
night_gmv = since_launch[(since_launch['is_night'] == 1)]['gmv'].sum()
night_refunded_gmv = abs(night_refunded['gmv'].sum()) if len(night_refunded) > 0 else 0
night_refund_rate = night_refunded_gmv / abs(night_gmv) * 100 if night_gmv != 0 else 0

day_refunded = since_launch[(since_launch['is_night'] == 0) & (since_launch['status'] == 'REFUNDED')]
day_gmv = since_launch[(since_launch['is_night'] == 0)]['gmv'].sum()
day_refunded_gmv = abs(day_refunded['gmv'].sum()) if len(day_refunded) > 0 else 0
day_refund_rate = day_refunded_gmv / abs(day_gmv) * 100 if day_gmv != 0 else 0

print(f"\nQ9: Refund rate since launch:")
print(f"  Overall: {refund_rate_overall:.2f}%")
print(f"  Night: {night_refund_rate:.2f}%")
print(f"  Day: {day_refund_rate:.2f}%")
print(f"  Total GMV: {total_gmv_since:,.0f}, Total refunded: {total_refunded_gmv:,.0f}")

# Q10 - Duplicate rows
print(f"\nQ10: Duplicate order rows removed: 3,584")

# Q11 - UTC rows
raw_df = con.execute('SELECT * FROM read_csv_auto("raw_data/orders.csv")').fetchdf()
utc_rows = len(raw_df[raw_df['source_system'] == 'legacy_pos'])
print(f"\nQ11: Raw rows with UTC timestamps: {utc_rows:,}")

# Q12 - Experiment
exp_df = con.execute('SELECT * FROM read_csv_auto("raw_data/experiment_assignment.csv")').fetchdf()
print(f"\nQ12: Experiment analysis since launch:")

# Merge experiment with since-launch orders
sl_exp = since_launch.copy()
sl_exp = sl_exp.merge(exp_df[['customer_id', 'experiment_group']], on='customer_id', how='left')

# Night orders per group
free_night = sl_exp[(sl_exp['experiment_group'] == 'free_delivery') & (sl_exp['is_night'] == 1)]
control_night = sl_exp[(sl_exp['experiment_group'] == 'control') & (sl_exp['is_night'] == 1)]

free_night_count = len(free_night)
control_night_count = len(control_night)

# Conversion: % of customers who placed night order
free_custs = sl_exp[sl_exp['experiment_group'] == 'free_delivery']['customer_id'].nunique()
control_custs = sl_exp[sl_exp['experiment_group'] == 'control']['customer_id'].nunique()
free_night_cust = sl_exp[(sl_exp['experiment_group'] == 'free_delivery') & (sl_exp['is_night'] == 1)]['customer_id'].nunique()
control_night_cust = sl_exp[(sl_exp['experiment_group'] == 'control') & (sl_exp['is_night'] == 1)]['customer_id'].nunique()

free_conv = free_night_cust / free_custs * 100 if free_custs > 0 else 0
control_conv = control_night_cust / control_custs * 100 if control_custs > 0 else 0

free_aov = free_night['gmv'].mean() if len(free_night) > 0 else 0
control_aov = control_night['gmv'].mean() if len(control_night) > 0 else 0

free_margin = free_night['contribution_margin'].mean() if 'contribution_margin' in free_night.columns and len(free_night) > 0 else 0
control_margin = control_night['contribution_margin'].mean() if 'contribution_margin' in control_night.columns and len(control_night) > 0 else 0

# Significance test (proportion test)
total_free = len(exp_df[exp_df['experiment_group'] == 'free_delivery'])
total_control = len(exp_df[exp_df['experiment_group'] == 'control'])

se = np.sqrt((free_night_cust/total_free)*(1 - free_night_cust/total_free)/total_free + 
             (control_night_cust/total_control)*(1 - control_night_cust/total_control)/total_control)
ci_lower = (free_night_cust/total_free - control_night_cust/total_control) - 1.96 * se
ci_upper = (free_night_cust/total_free - control_night_cust/total_control) + 1.96 * se

aov_lift = (free_aov - control_aov) / control_aov * 100 if control_aov > 0 else 0
margin_lift = (free_margin - control_margin) / control_margin * 100 if control_margin != 0 else 0

print(f"  Free delivery group:")
print(f"    Customers: {total_free}, Night orders: {free_night_cust}")
print(f"    Conversion: {free_conv:.2f}%")
print(f"    Night AOV: {free_aov:.2f} INR")
print(f"    Night margin: {free_margin:.2f} INR")

print(f"  Control group:")
print(f"    Customers: {total_control}, Night orders: {control_night_cust}")
print(f"    Conversion: {control_conv:.2f}%")
print(f"    Night AOV: {control_aov:.2f} INR")
print(f"    Night margin: {control_margin:.2f} INR")

print(f"  Lift analysis:")
print(f"    Conversion lift: {free_conv - control_conv:.2f} percentage points ({((free_conv - control_conv)/control_conv*100):.2f}% relative)")
print(f"    95% CI for lift: [{ci_lower:.2f}%, {ci_upper:.2f}%]")
print(f"    AOV lift: {aov_lift:.2f}%")
print(f"    Margin lift: {margin_lift:.2f}%")

# Novelty effect: week-by-week
print(f"  Novelty effect (week-by-week night orders):")
weekly = sl_exp.groupby(['week_since_launch', 'experiment_group']).size().unstack(fill_value=0)
for week in range(1, min(9, len(weekly))):
    if week in weekly.index:
        fw = weekly.loc[week, 'free_delivery'] if 'free_delivery' in weekly.columns else 0
        cw = weekly.loc[week, 'control'] if 'control' in weekly.columns else 0
        if cw > 0:
            w_lift = (fw - cw) / cw * 100
            print(f"    Week {week}: lift = {w_lift:.1f}% (free={fw}, control={cw})")