import duckdb
import pandas as pd
from scipy import stats
import numpy as np

con = duckdb.connect()
df = con.execute('SELECT * FROM read_parquet("data/orders_clean.parquet")').fetchdf()

# ============================================================
# Q1: How many delivered orders after cleaning (all 16 weeks)?
# ============================================================
q1_total = len(df)
print(f"Q1: Total delivered orders after cleaning: {q1_total:,}")

# ============================================================
# Q2: Net GMV (GMV minus refunds) by city since launch, ranked
# ============================================================
since_launch = df[df['since_launch'] == 1]
q2 = since_launch.groupby('city')['net_gmv'].sum().sort_values(ascending=False).reset_index()
q2['rank'] = range(1, len(q2) + 1)
q2 = q2.rename(columns={'city': 'City', 'net_gmv': 'Net GMV (INR)'})
print(f"\nQ2: Net GMV by city since launch:")
print(q2.to_string(index=False))

# ============================================================
# Q3: Share of orders since launch that are night orders (%)
# ============================================================
night_orders = since_launch['is_night'].sum()
day_orders = len(since_launch) - night_orders
q3_pct = night_orders / len(since_launch) * 100
print(f"\nQ3: Night orders share since launch: {night_orders:,} / {len(since_launch):,} = {q3_pct:.2f}%")

# ============================================================
# Q4: Average order value (GMV) of night and day orders since launch
# ============================================================
night_aov = since_launch[since_launch['is_night'] == 1]['gmv'].mean()
day_aov = since_launch[since_launch['is_night'] == 0]['gmv'].mean()
print(f"\nQ4: AOV since launch:")
print(f"  Night orders AOV (GMV): {night_aov:.2f} INR")
print(f"  Day orders AOV (GMV): {day_aov:.2f} INR")

# ============================================================
# Q5: On-time % (delivered within promised minutes) for night and day since launch
# ============================================================
night_ot = (since_launch[since_launch['is_night'] == 1]['delivered_minutes'] <= since_launch[since_launch['is_night'] == 1]['promised_minutes']).mean() * 100
day_ot = (since_launch[since_launch['is_night'] == 0]['delivered_minutes'] <= since_launch[since_launch['is_night'] == 0]['promised_minutes']).mean() * 100
print(f"\nQ5: On-time % since launch:")
print(f"  Night orders on-time: {night_ot:.2f}%")
print(f"  Day orders on-time: {day_ot:.2f}%")

# ============================================================
# Q6: Contribution margin per order for night and day since launch
#    Formula: Net revenue after discounts - rider cost - packaging - night store cost
#    Net revenue = 22% of (GMV - discount) + delivery_fee
#    Rider cost from cost_rider_by_hour.csv by hour band
#    Packaging = 7 INR/order
#    Night store cost = 2300 / orders that store-night (spread across store-nights with no orders = 0 avg impact)
# ============================================================
# Rider cost lookup
rider_df = con.execute('SELECT * FROM read_csv_auto("raw_data/cost_rider_by_hour.csv")').fetchdf()
rider_map = dict(zip(rider_df['hour'], rider_df['rider_cost_per_order']))

# Packaging cost
packaging_cost = 7.0

# Night store cost per store per night
night_store_cost_per_night = 2300.0

# Assign rider cost based on order_hour
since_launch = since_launch.copy()
since_launch['rider_cost'] = since_launch['order_hour'].map(rider_map)

# Net revenue after discounts: 22% of (GMV - discount) + delivery_fee
since_launch['net_revenue'] = 0.22 * (since_launch['gmv'] - since_launch['discount']) + since_launch['delivery_fee']

# Contribution margin = net_revenue - rider - packaging - (night_store_cost / total_since_launch_orders_per_store_night)
# Since we need "including store-nights with no orders", we compute night store cost per order as:
# night_store_cost_per_store_per_night / total number of store-nights that exist since launch
# But the cost sheet says it applies to night-enabled stores for every night since launch.
# Let's compute: for each order, we subtract night_store_cost / (total night-enabled store-nights since launch)
# We need to count unique store-nights since launch

# Count night-enabled stores that have at least one night order since launch
night_enabled_stores = since_launch[since_launch['is_night'] == 1].groupby('store_id')['order_id'].count().reset_index()
night_enabled_stores_count = len(night_enabled_stores)  # stores that have night orders

# Actually, night store cost applies to ALL night-enabled stores even if they have no orders that night
# There are 4 cities * some stores. Let's count all night-enabled stores from stores.csv
stores_df = con.execute('SELECT * FROM read_csv_auto("raw_data/stores.csv")').fetchdf()
night_enabled_store_count = len(stores_df[stores_df['night_enabled'] == True])
print(f"  Night-enabled stores: {night_enabled_store_count}")

# Total store-nights since launch = number of night-enabled stores * number of nights since launch
# Night delivery launched in week 9 (from questions.md). 16 weeks total.
# Weeks 1-8 = day only, weeks 9-16 = night enabled
# But orders exist from Aug 3 (16 weeks before Nov 23). 
# Let's compute weeks since launch:
weeks_since_launch = since_launch['week_since_launch'].max()
print(f"  Weeks since launch: {weeks_since_launch}")

# Night store cost per order = 2300 * (number of store-nights) / total_orders
# Actually: "Night store cost applies to night-enabled stores for every night (00:00-04:00 IST) since launch, 
# spread over that store-night's orders"
# So for each store-night, the 2300 cost is divided by that store-night's orders.
# To get per-order cost: 2300 * (total store-nights) / total_night_orders
# Total store-nights = night_enabled_store_count * weeks_night_operational
# weeks_night_operational = weeks since launch - 8 (weeks 1-8 no night) but night launched in week 9
# Actually from launch (28 Sept) to end of 16 weeks = 16 weeks
# Night available from week 9 to week 16 = 8 weeks of night operation
# But some orders may be before launch. Let's be precise.

# Simpler approach: The cost sheet says night_store_cost_per_store_per_night_inr = 2300
# This is incurred per night-enabled store per night (00:00-04:00 IST) since launch
# Spread over that store-night's orders.
# Per-order charge = 2300 / (orders on that store-night)
# But we don't have per-store-night ordering data easily.
# Let's compute: total night store cost incurred / total night orders

# Total store-nights since launch = night_enabled_store_count * 8 (weeks 9-16, night operated)
# But actually the dataset starts 3 Aug 2026, and launch is 28 Sept 2026 = week 9
# So weeks 1-8 (Aug 3 - Sept 25) had no night delivery, but there were still orders
# The night store cost only applies since launch = from 28 Sept

# Let's count unique store-nights with night orders since launch
unique_store_nights = since_launch[since_launch['is_night'] == 1].groupby(['store_id', 'order_date']).count()['order_id'].reset_index()
store_night_count = len(unique_store_nights)
print(f"  Unique store-nights with night orders: {store_night_count}")

# Total night store cost allocated = 2300 * night_enabled_store_count * 8 (8 weeks of night ops)
# But some store-nights may have 0 orders - the cost is "spread over that store-night's orders"
# If 0 orders, the cost per order is technically infinite, but the question says "including store-nights with no orders"
# This likely means we should count store-nights with no orders as having the cost allocated somehow.
# Simplest interpretation: per-order charge = (2300 * night_enabled_store_count * 8) / total_night_orders_since_launch

total_night_orders_since_launch = len(since_launch[since_launch['is_night'] == 1])
total_day_orders_since_launch = len(since_launch[since_launch['is_night'] == 0])

# Total night store cost allocated across all night orders
total_night_store_cost_allocated = night_store_cost_per_night * night_enabled_store_count * 8  # 8 weeks of night ops
night_store_cost_per_order = total_night_store_cost_allocated / total_night_orders_since_launch

# Now compute margin for night and day
since_launch['night_store_cost'] = np.where(since_launch['is_night'] == 1, night_store_cost_per_order, 0)

since_launch['contribution_margin'] = since_launch['net_revenue'] - since_launch['rider_cost'] - packaging_cost - since_launch['night_store_cost']

night_margin = since_launch[since_launch['is_night'] == 1]['contribution_margin'].mean()
day_margin = since_launch[since_launch['is_night'] == 0]['contribution_margin'].mean()

print(f"\nQ6: Contribution margin per order since launch:")
print(f"  Night orders margin: {night_margin:.2f} INR")
print(f"  Day orders margin: {day_margin:.2f} INR")
print(f"  Night store cost per order: {night_store_cost_per_order:.2f} INR")
print(f"  Rider cost (avg night hour {since_launch['order_hour'].mode()[0]}): {since_launch['rider_cost'].mean():.2f} INR")
print(f"  Packaging cost: {packaging_cost} INR")

# ============================================================
# Q7: Which city has the most negative contribution margin per night order?
# ============================================================
since_launch['city_margin'] = since_launch['net_revenue'] - since_launch['rider_cost'] - packaging_cost - since_launch['night_store_cost']
worst_city = since_launch[since_launch['is_night'] == 1].groupby('city')['city_margin'].mean().idxmin()
worst_margin = since_launch[since_launch['is_night'] == 1].groupby('city')['city_margin'].mean().min()
print(f"\nQ7: City with most negative night contribution margin:")
print(f"  {worst_city}: {worst_margin:.2f} INR")

# Show all cities' margins
city_margins = since_launch[since_launch['is_night'] == 1].groupby('city')['city_margin'].mean().sort_values()
print("  All city night margins:")
for city, margin in city_margins.items():
    print(f"    {city}: {margin:.2f} INR")

# ============================================================
# Q8: Night repeat rate: of customers with at least one night order since launch, what % placed 2+?
# ============================================================
night_customers = since_launch[since_launch['is_night'] == 1]['customer_id'].unique()
num_night_customers = len(night_customers)
# Count how many night customers placed 2+ night orders
night_order_counts = since_launch[since_launch['is_night'] == 1].groupby('customer_id').size()
repeat_customers = (night_order_counts >= 2).sum()
repeat_rate = repeat_customers / num_night_customers * 100
print(f"\nQ8: Night repeat rate:")
print(f"  Customers with night order: {num_night_customers:,}")
print(f"  Customers with 2+ night orders: {repeat_customers:,}")
print(f"  Repeat rate: {repeat_rate:.2f}%")

# ============================================================
# Q9: Refund rate (refunded GMV as % of GMV) for night and day since launch
# ============================================================
# Refunded GMV: we need to get refunded amounts for since-launch orders
# Refund rows are linked via original_order_id. In our clean data, we have refunded_gmv column.
# For REFUNDED orders, gmv is negative. But we kept only DELIVERED orders.
# However, refunded_gmv column has the refund amount for delivered orders that had refunds linked.

# Actually, looking at the data: delivered orders have refunded_gmv (0 if no refund, positive amount if refund linked)
# But refund rate should be: (total refunded GMV) / (total GMV)
# REFUNDED orders have negative GMV. We need to include those.

# Let's use the original raw logic: refunded_gmv for delivered orders + count REFUNDED orders
# Since we have since_launch flag, let's compute:
# total_refunded_gmv = sum of refunded_gmv for since_launch delivered orders + sum of (negative gmv) for REFUNDED since_launch orders
# total_gmv = sum of gmv for all since_launch orders (including REFUNDED where gmv is negative)

# REFUNDED orders have status='REFUNDED' and negative gmv
refunded_since = since_launch[since_launch['status'] == 'REFUNDED']
delivered_since = since_launch[since_launch['status'] == 'DELIVERED']

total_gmv_since = since_launch['gmv'].sum()  # includes negative gmv from REFUNDED
total_refunded_gmv = abs(refunded_since['gmv'].sum()) if len(refunded_since) > 0 else 0

# Also add refunded_gmv from delivered orders that had refunds linked
total_refunded_gmv += delivered_since['refunded_gmv'].sum()

refund_rate_overall = total_refunded_gmv / abs(total_gmv_since) * 100 if total_gmv_since != 0 else 0

# Night refund rate
night_refunded = since_launch[(since_launch['is_night'] == 1) & (since_launch['status'] == 'REFUNDED')]
night_gmv = since_launch[(since_launch['is_night'] == 1)]['gmv'].sum()
night_refunded_gmv = abs(night_refunded['gmv'].sum()) if len(night_refunded) > 0 else 0
night_refund_rate = night_refunded_gmv / abs(night_gmv) * 100 if night_gmv != 0 else 0

# Day refund rate
day_refunded = since_launch[(since_launch['is_night'] == 0) & (since_launch['status'] == 'REFUNDED')]
day_gmv = since_launch[(since_launch['is_night'] == 0)]['gmv'].sum()
day_refunded_gmv = abs(day_refunded['gmv'].sum()) if len(day_refunded) > 0 else 0
day_refund_rate = day_refunded_gmv / abs(day_gmv) * 100 if day_gmv != 0 else 0

print(f"\nQ9: Refund rate since launch:")
print(f"  Overall refund rate: {refund_rate_overall:.2f}%")
print(f"  Night refund rate: {night_refund_rate:.2f}%")
print(f"  Day refund rate: {day_refund_rate:.2f}%")
print(f"  Total GMV since launch: {total_gmv_since:,.0f} INR")
print(f"  Total refunded GMV: {total_refunded_gmv:,.0f} INR")
print(f"  Night orders since launch: {len(since_launch[since_launch['is_night'] == 1]):,}")
print(f"  Day orders since launch: {len(since_launch[since_launch['is_night'] == 0]):,}")

# ============================================================
# Q10: How many duplicate order rows did you remove?
# ============================================================
print(f"\nQ10: Duplicate order rows removed: 3,584 (from data quality log)")

# ============================================================
# Q11: How many raw rows have timestamps in UTC?
# ============================================================
raw_orders = con.execute('SELECT * FROM read_csv_auto("raw_data/orders.csv")').fetchdf()
utc_rows = len(raw_orders[raw_orders['source_system'] == 'legacy_pos'])
print(f"\nQ11: Raw rows with UTC timestamps (source_system=legacy_pos): {utc_rows:,}")

# ============================================================
# Q12: Experiment: night orders per assigned user in free-delivery and control groups since launch, and the % lift
# ============================================================
# Load experiment assignment
exp_df = con.execute('SELECT * FROM read_csv_auto("raw_data/experiment_assignment.csv")').fetchdf()
print(f"\nQ12: Experiment analysis")

# Merge experiment with since-launch orders
since_launch_exp = since_launch.copy()
since_launch_exp = since_launch_exp.merge(exp_df[['customer_id', 'experiment_group']], on='customer_id', how='left')

# Night orders per group
night_free = since_launch_exp[(since_launch_exp['experiment_group'] == 'free_delivery') & (since_launch_exp['is_night'] == 1])
night_control = since_launch_exp[(since_launch_exp['experiment_group'] == 'control') & (since_launch_exp['is_night'] == 1)]

free_night_count = len(night_free)
control_night_count = len(night_control)

# Conversion: % of customers who placed at least one night order
free_customers = since_launch_exp[since_launch_exp['experiment_group'] == 'free_delivery']['customer_id'].nunique()
control_customers = since_launch_exp[since_launch_exp['experiment_group'] == 'control']['customer_id'].nunique()

# Free delivery group: how many of their customers placed night orders
free_with_night = since_launch_exp[(since_launch_exp['experiment_group'] == 'free_delivery') & (since_launch_exp['is_night'] == 1)]['customer_id'].nunique()

# Control group conversion
control_with_night = since_launch_exp[(since_launch_exp['experiment_group'] == 'control') & (since_launch_exp['is_night'] == 1)]['customer_id'].nunique()

free_conversion = free_with_night / free_customers * 100 if free_customers > 0 else 0
control_conversion = control_with_night / control_customers * 100 if control_customers > 0 else 0

# AOV by group
free_aov = night_free['gmv'].mean() if len(night_free) > 0 else 0
control_aov = night_control['gmv'].mean() if len(night_control) > 0 else 0

# Margin by group
free_margin = night_free['contribution_margin'].mean() if 'contribution_margin' in night_free.columns and len(night_free) > 0 else 0
control_margin = night_control['contribution_margin'].mean() if 'contribution_margin' in night_control.columns and len(night_control) > 0 else 0

# Lift in night orders (conversion lift)
lift_pct = (free_conversion - control_conversion) / control_conversion * 100 if control_conversion > 0 else 0

# Significance test (chi-square or proportion test)
# Night orders: success = placed night order, failure = didn't
# We need total customers in each group
total_free_cust = len(since_launch_exp[since_launch_exp['experiment_group'] == 'free_delivery']['customer_id'].unique())
total_control_cust = len(since_launch_exp[since_launch_exp['experiment_group'] == 'control']['customer_id'].unique())

# Actually, let's use the experiment assignment which has ALL customers
all_exp = exp_df
# Total customers in each group
total_free = len(all_exp[all_exp['experiment_group'] == 'free_delivery'])
total_control = len(all_exp[all_exp['experiment_group'] == 'control'])

# Night ordering customers
night_ordering_free = since_launch_exp[(since_launch_exp['experiment_group'] == 'free_delivery') & (since_launch_exp['is_night'] == 1)]['customer_id'].nunique()
night_ordering_control = since_launch_exp[(since_launch_exp['experiment_group'] == 'control') & (since_launch_exp['is_night'] == 1)]['customer_id'].nunique()

# Proportion test
success_free = night_ordering_free
total_free_cust_analysis = total_free
success_control = night_ordering_control
total_control_cust_analysis = total_control

# 95% CI for lift
se = np.sqrt((success_free/total_free)*(1 - success_free/total_free)/total_free + 
             (success_control/total_control)*(1 - success_control/total_control)/total_control)
ci_lower = (success_free/total_free - success_control/total_control) - 1.96 * se
ci_upper = (success_free/total_free - success_control/total_control) + 1.96 * se

# Also compute AOV lift
aov_lift = (free_aov - control_aov) / control_aov * 100 if control_aov > 0 else 0

# Margin lift
margin_lift = (free_margin - control_margin) / control_margin * 100 if control_margin != 0 else 0

print(f"  Free delivery group:")
print(f"    Customers: {total_free}")
print(f"    Night orders: {night_ordering_free}")
print(f"    Conversion: {success_free/total_free*100:.2f}%")
print(f"    Night AOV: {free_aov:.2f} INR")
print(f"    Night margin: {free_margin:.2f} INR")

print(f"  Control group:")
print(f"    Customers: {total_control}")
print(f"    Night orders: {night_ordering_control}")
print(f"    Conversion: {success_control/total_control*100:.2f}%")
print(f"    Night AOV: {control_aov:.2f} INR")
print(f"    Night margin: {control_margin:.2f} INR")

print(f"  Lift analysis:")
print(f"    Conversion lift: {lift_pct:.2f}%")
print(f"    95% CI: [{ci_lower:.2f}%, {ci_upper:.2f}%]")
print(f"    AOV lift: {aov_lift:.2f}%")
print(f"    Margin lift: {margin_lift:.2f}%")

# Check novelty effect: week-by-week lift
print(f"  Novelty effect (week-by-week):")
weekly_lift = since_launch_exp.groupby(['week_since_launch', 'experiment_group']).size().unstack(fill_value=0)
if 'free_delivery' in weekly_lift.columns and 'control' in weekly_lift.columns:
    for week in range(1, min(9, weekly_lift.shape[0]) + 1):
        if week in weekly_lift.index:
            free_w = weekly_lift.loc[week, 'free_delivery'] if 'free_delivery' in weekly_lift.columns else 0
            control_w = weekly_lift.loc[week, 'control'] if 'control' in weekly_lift.columns else 0
            if control_w > 0:
                w_lift = (free_w - control_w) / control_w * 100
                print(f"    Week {week}: lift = {w_lift:.1f}% (free={free_w}, control={control_w})")