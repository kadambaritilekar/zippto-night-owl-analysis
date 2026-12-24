# test_setup.py — verifies our environment
import pandas as pd
import duckdb
import numpy as np
print("✅ pandas:", pd.__version__)
print("✅ duckdb:", duckdb.__version__)
print("✅ numpy:", np.__version__)

# Quick data load test
df = pd.read_csv("raw_data/orders.csv", nrows=3)
print("\n✅ Orders sample loaded:")
print(df[['order_id', 'city', 'status', 'gmv']].head())