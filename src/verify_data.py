import duckdb
con = duckdb.connect()
df = con.execute('SELECT COUNT(*) as total, city_clean as city, SUM(CASE WHEN is_night=1 THEN 1 ELSE 0 END) as night, SUM(CASE WHEN since_launch=1 THEN 1 ELSE 0 END) as since_l FROM read_parquet("data/orders_clean.parquet") GROUP BY city_clean').fetchdf()
print(df)
print('\nTotal rows:', len(df))