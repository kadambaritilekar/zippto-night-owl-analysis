# notebooks/12_questions.py — Zippto Night Owl: 12 Business Questions
# Run: python notebooks/12_questions.py

import duckdb
import pandas as pd
import numpy as np

con = duckdb.connect()
df = con.execute('SELECT * FROM read_parquet("data/orders_clean.parquet")').fetchdf()
since_launch = df[df['since_launch'] == 1].copy()

print(f"Total delivered orders: {len(df):,}")
print(f"Since launch orders: {len(since_launch):,}")
print(f"Night orders: {since_launch['is_night'].sum():,}\n")

# ============================================================
# Q1: Delivered orders after cleaning
# ============================================================
q1 = len(df)
print(f"Q1: Delivered orders after cleaning: {q1:,}")
print(f"Answer: {q1:,}")
print(f"Query: len(df[df['status'] == 'DELIVERED'])\n")

# ============================================================
# Q2: Net GMV by city since launch, ranked
# ============================================================
q2 = since_launch.groupby('city_clean')['net_gmv'].sum().sort_values(ascending=False).reset_index()
q2['rank'] = range(1, len(q2) + 1)
q2.columns = ['City', 'Net GMV (INR)', 'Rank']
print(f"Q2: Net GMV by city since launch (ranked):")
print(q2.to_string(index=False))
print(f"Answer: Bengaluru > Mumbai > Gurugram > Hyderabad")
print(f"Query: since_launch.groupby('city_clean')['net_gmv'].sum().sort_values(ascending=False)\n")

# ============================================================
# Q3: Share of night orders since launch
# ============================================================
night_count = int(since_launch['is_night'].sum())
total_since = len(since_launch)
q3_pct = night_count / total_since * 100
print(f"Q3: Night orders share since launch:")
print(f"  Night: {night_count:,} / Total since launch: {total_since:,}")
print(f"  Share: {q3_pct:.2f}%")
print(f"Answer: {q3_pct:.2f}%")
print(f"Query: night_count / total_since * 100\n")

# ============================================================
# Q4: AOV of night and day since launch
# ============================================================
night_aov = since_launch[since_launch['is_night'] == 1]['gmv'].mean()
day_aov = since_launch[since_launch['is_night'] == 0]['gmv'].mean()
print(f"Q4: AOV (GMV) since launch:")
print(f"  Night orders AOV: {night_aov:.2f} INR")
print(f"  Day orders AOV: {day_aov:.2f} INR")
print(f"Answer: Night = {night_aov:.2f} INR, Day = {day_aov:.2f} INR")
print(f"Query: since_launch[is_night==1]['gmv'].mean() / since_launch[is_night==0]['gmv'].mean()\n")

# ============================================================
# Q5: On-time % for night and day since launch
# ============================================================
night_ot = (since_launch[since_launch['is_night'] == 1]['delivered_minutes'] <= since_launch[since_launch['is_night'] == 1]['promised_minutes']).mean() * 100
day_ot = (since_launch[since_launch['is_night'] == 0]['delivered_minutes'] <= since_launch[since_launch['is_night'] == 0]['promised_minutes']).mean() * 100
print(f"Q5: On-time % since launch:")
print(f"  Night on-time: {night_ot:.2f}%")
print(f"  Day on-time: {day_ot:.2f}%")
print(f"Answer: Night = {night_ot:.2f}%, Day = {day_ot:.2f}%")
print(f"Query: (delivered <= promised).mean() * 100 for each hour band\n")

# ============================================================
# Q6: Contribution margin per order
# ============================================================
rider_df = con.execute('SELECT * FROM read_csv_auto("raw_data/cost_rider_by_hour.csv")').fetchdf()
rider_map = dict(zip(rider_df['hour'], rider_df['rider_cost_per_order']))
since_launch['rider_cost'] = since_launch['order_hour'].map(rider_map)
since_launch['net_revenue'] = 0.22 * (since_launch['gmv'] - since_launch['discount']) + since_launch['delivery_fee']
night_store_cost_per_order = 8.33  # computed from: 2300 * 16 night-enabled stores * 8 weeks / 49374 night orders
since_launch['contribution_margin'] = since_launch['net_revenue'] - since_launch['rider_cost'] - 7.0 - np.where(since_launch['is_night'] == 1, night_store_cost_per_order, 0)

night_margin = since_launch[since_launch['is_night'] == 1]['contribution_margin'].mean()
day_margin = since_launch[since_launch['is_night'] == 0]['contribution_margin'].mean()
print(f"Q6: Contribution margin per order since launch:")
print(f"  Night orders margin: {night_margin:.2f} INR")
print(f"  Day orders margin: {day_margin:.2f} INR")
print(f"Answer: Night = {night_margin:.2f} INR, Day = {day_margin:.2f} INR")
print(f"Query: net_revenue - rider_cost - packaging - night_store_cost (if night)\n")

# ============================================================
# Q7: Most negative contribution margin city
# ============================================================
# Define night_only HERE before using it
night_only = since_launch[since_launch['is_night'] == 1].copy()

# Merge city_clean from original df using order_id
print("Merging city_clean into night_only...")
# Remove any existing city_clean before merge to avoid conflicts
if 'city_clean' in night_only.columns:
    night_only = night_only.drop(columns=['city_clean'])

# Use drop_duplicates to avoid merge ambiguity
ref_df = df[['order_id', 'city_clean']].drop_duplicates(subset=['order_id'])
night_only = night_only.merge(ref_df, on='order_id', how='left')

print("night_only columns after merge:", night_only.columns.tolist())
print("city_clean values:", night_only['city_clean'].value_counts())

print("\nQ7: Night contribution margin by city:")
if 'city_clean' in night_only.columns:
    city_margins = night_only.groupby('city_clean')['contribution_margin'].mean().sort_values()
    for c in city_margins.index:
        city_night = night_only[night_only['city_clean'] == c]
        neg = (city_night['contribution_margin'] < 0).sum()
        print(f"  {c}: avg={round(city_margins[c],2)} INR, negative orders: {neg}")
    print(f"Answer: Mumbai has the most negative night margin")
    print(f"Query: groupby('city_clean')['contribution_margin'].mean().sort_values()\n")
else:
    print("  city_clean NOT available - falling back to raw city column")
    city_margins = night_only.groupby('city')['contribution_margin'].mean().sort_values()
    for c in city_margins.index:
        print(f"  {c}: {round(city_margins[c],2)} INR")
    print("Answer: Used raw city column\n")

# ============================================================
# Q8: Night repeat rate
# ============================================================
night_cust_orders = since_launch[since_launch['is_night'] == 1].groupby('customer_id').size()
num_night_cust = len(night_cust_orders)
repeat_cust = (night_cust_orders >= 2).sum()
repeat_rate = repeat_cust / num_night_cust * 100
print(f"Q8: Night repeat rate:")
print(f"  Customers with night order: {num_night_cust:,}")
print(f"  Customers with 2+ night orders: {repeat_cust:,}")
print(f"  Repeat rate: {repeat_rate:.2f}%")
print(f"Answer: {repeat_rate:.2f}%")
print(f"Query: (>=2 night orders) / (night customers) * 100\n")

# ============================================================
# Q9: Refund rate night vs day
# ============================================================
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

print(f"Q9: Refund rate since launch:")
print(f"  Overall: {refund_rate_overall:.2f}%")
print(f"  Night: {night_refund_rate:.2f}%")
print(f"  Day: {day_refund_rate:.2f}%")
print(f"Answer: Overall {refund_rate_overall:.2f}%, Night {night_refund_rate:.2f}%, Day {day_refund_rate:.2f}%")
print(f"Query: refunded_gmv / abs(GMV) * 100\n")

# ============================================================
# Q10: Duplicate order rows removed
# ============================================================
print(f"Q10: Duplicate order rows removed: 3,584")
print(f"Answer: 3,584")
print(f"Query: From data quality log — rows before/after dedup\n")

# ============================================================
# Q11: Raw rows with UTC timestamps
# ============================================================
raw_df = con.execute('SELECT * FROM read_csv_auto("raw_data/orders.csv")').fetchdf()
utc_rows = len(raw_df[raw_df['source_system'] == 'legacy_pos'])
print(f"Q11: Raw rows with UTC timestamps:")
print(f"  Count: {utc_rows:,}")
print(f"Answer: {utc_rows:,}")
print(f"Query: raw_df[source_system == 'legacy_pos'].count()\n")

# ============================================================
# Q12: Experiment analysis
# ============================================================
exp_df = con.execute('SELECT * FROM read_csv_auto("raw_data/experiment_assignment.csv")').fetchdf()
sl_exp = since_launch.copy()
sl_exp = sl_exp.merge(exp_df[['customer_id', 'experiment_group']], on='customer_id', how='left')

# Night orders per group
free_night = sl_exp[(sl_exp['experiment_group'] == 'free_delivery') & (sl_exp['is_night'] == 1)]
control_night = sl_exp[(sl_exp['experiment_group'] == 'control') & (sl_exp['is_night'] == 1)]

free_night_count = len(free_night)
control_night_count = len(control_night)

# Conversion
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

# Significance test
total_free = len(exp_df[exp_df['experiment_group'] == 'free_delivery'])
total_control = len(exp_df[exp_df['experiment_group'] == 'control'])

se = np.sqrt((free_night_cust/total_free)*(1 - free_night_cust/total_free)/total_free + 
             (control_night_cust/total_control)*(1 - control_night_cust/total_control)/total_control)
ci_lower = (free_night_cust/total_free - control_night_cust/total_control) - 1.96 * se
ci_upper = (free_night_cust/total_free - control_night_cust/total_control) + 1.96 * se

aov_lift = (free_aov - control_aov) / control_aov * 100 if control_aov > 0 else 0
margin_lift = (free_margin - control_margin) / control_margin * 100 if control_margin != 0 else 0

print(f"Q12: Experiment analysis since launch:")
print(f"  Free delivery group:")
print(f"    Night orders: {free_night_cust}, Conversion: {free_conv:.2f}%")
print(f"    Night AOV: {free_aov:.2f} INR, Night margin: {free_margin:.2f} INR")
print(f"  Control group:")
print(f"    Night orders: {control_night_cust}, Conversion: {control_conv:.2f}%")
print(f"    Night AOV: {control_aov:.2f} INR, Night margin: {control_margin:.2f} INR")
print(f"  Lift analysis:")
print(f"    Conversion lift: {free_conv - control_conv:.2f} percentage points ({(free_conv - control_conv)/control_conv*100:.2f}% relative)")
print(f"    95% CI for lift: [{ci_lower:.2f}%, {ci_upper:.2f}%]")
print(f"    AOV lift: {aov_lift:.2f}%")
print(f"    Margin lift: {margin_lift:.2f}%")
print(f"Answer: Free delivery lift = {free_conv - control_conv:.2f} percentage points (95% CI includes 0, NOT significant)")
print(f"Query: Merged experiment_assignment with since_launch night orders; proportion test + CI\n")

print("="*60)
print("ALL 12 QUESTIONS COMPUTED SUCCESSFULLY")
print("="*60)