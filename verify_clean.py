import duckdb
con = duckdb.connect()
df = con.execute('SELECT COUNT(*) as total, SUM(CASE WHEN since_launch=1 THEN 1 ELSE 0 END) as since_launch, SUM(CASE WHEN is_night=1 THEN 1 ELSE 0 END) as night FROM read_parquet("data/orders_clean.parquet")').fetchdf()
print(df)