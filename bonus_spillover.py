import duckdb
import numpy as np

con = duckdb.connect()
df = con.execute('SELECT * FROM read_parquet("data/orders_clean.parquet")').fetchdf()
since_launch = df[df['since_launch'] == 1].copy()

# Step 1: Identify night customers
night_cust_ids = set(since_launch[since_launch['is_night'] == 1]['customer_id'].unique())
num_night_cust = len(night_cust_ids)

# Step 2: Count day orders by night customers
night_cust_day = since_launch[
    (since_launch['is_night'] == 0) & 
    (since_launch['customer_id'].isin(night_cust_ids))
]
night_cust_day_count = len(night_cust_day)

# Step 3: Count day orders by ALL customers
all_cust_day = since_launch[since_launch['is_night'] == 0]
all_cust_day_count = len(all_cust_day)
all_cust_count = since_launch['customer_id'].nunique()

# Step 3: Compute spillover ratio
# = (day orders per night customer) / (day orders per all customers)
day_per_night_cust = night_cust_day_count / num_night_cust if num_night_cust > 0 else 0
day_per_all_cust = all_cust_day_count / all_cust_count if all_cust_count > 0 else 0

spillover_ratio = day_per_night_cust / day_per_all_cust if day_per_all_cust > 0 else 0

# Step 4: Also compute % of night customers who place ANY day order
night_cust_with_day = since_launch[
    (since_launch['is_night'] == 0) & 
    (since_launch['customer_id'].isin(night_cust_ids))
]['customer_id'].nunique()
night_cust_with_day_pct = night_cust_with_day / num_night_cust * 100 if num_night_cust > 0 else 0

print("="*60)
print("NIGHT → DAY SPILLOVER ANALYSIS")
print("="*60)
print(f"Night customers (since launch): {num_night_cust:,}")
print(f"Night customers with ≥1 day order: {night_cust_with_day:,} ({night_cust_with_day_pct:.1f}%)")
print(f"Total day orders by night customers: {night_cust_day_count:,}")
print(f"")
print(f"Day orders per ALL customers: {day_per_all_cust:.2f}")
print(f"Day orders per NIGHT customers: {day_per_night_cust:.2f}")
print(f"")
print(f"SPILLOVER RATIO: {spillover_ratio:.3f}")
print(f"")
if spillover_ratio > 1.0:
    print(f"✅ SPILLOVER EFFECT: Night customers order {spillover_ratio:.2f}x more during day than average customer")
else:
    print(f"⚠️  CANNIBALIZATION EFFECT: Night customers order {spillover_ratio:.2f}x LESS during day than average customer (ratio < 1.0)")
print(f"")
print(f"Interpretation:")
if spillover_ratio > 1.0:
    print(f"   Night delivery ADDS to overall demand — customers who order at night")
    print(f"   also order MORE during daytime hours.")
else:
    print(f"   Night delivery may CANNIBALIZE day orders — customers who order")
    print(f"   at night are less likely to order during daytime hours.")