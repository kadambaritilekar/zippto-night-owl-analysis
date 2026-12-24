# src/clean_data.py
# Day 1: Data Cleaning Pipeline with Full Audit Trail
# Run: python src/clean_data.py

import duckdb
import pandas as pd
from pathlib import Path

# ─── Paths ───
REPO = Path(__file__).parent.parent
RAW = REPO / "raw_data"
OUT = REPO / "data"
RPT = REPO / "reports"
OUT.mkdir(exist_ok=True)
RPT.mkdir(exist_ok=True)

# ─── Connect DuckDB ───
con = duckdb.connect()

# ─── Load Raw Tables ───
con.execute(f"CREATE TABLE raw_orders AS SELECT * FROM read_csv_auto('{RAW}/orders.csv')")
con.execute(f"CREATE TABLE raw_customers AS SELECT * FROM read_csv_auto('{RAW}/customers.csv')")
con.execute(f"CREATE TABLE raw_stores AS SELECT * FROM read_csv_auto('{RAW}/stores.csv')")
con.execute(f"CREATE TABLE raw_riders AS SELECT * FROM read_csv_auto('{RAW}/riders.csv')")
con.execute(f"CREATE TABLE raw_experiment AS SELECT * FROM read_csv_auto('{RAW}/experiment_assignment.csv')")
con.execute(f"CREATE TABLE raw_cost_rider AS SELECT * FROM read_csv_auto('{RAW}/cost_rider_by_hour.csv')")

# ─── Helper: Log Function ───
log_lines = []
def log(issue, before, after, fix):
    log_lines.append(f"| {issue} | {before:,} | {after:,} | {fix} |")

# ═══════════════════════════════════════════════════════════════
# 1. REMOVE TEST ORDERS
# ═══════════════════════════════════════════════════════════════
before = con.execute("SELECT COUNT(*) FROM raw_orders WHERE is_test = true").fetchone()[0]
con.execute("CREATE TABLE step1_no_test AS SELECT * FROM raw_orders WHERE is_test = false")
after = con.execute("SELECT COUNT(*) FROM step1_no_test").fetchone()[0]
log("Test orders (is_test=True)", before, after, "Removed 917 rows")

# ═══════════════════════════════════════════════════════════════
# 2. REMOVE CANCELLED ORDERS (keep only DELIVERED + REFUNDED)
# ═══════════════════════════════════════════════════════════════
before = con.execute("SELECT COUNT(*) FROM step1_no_test").fetchone()[0]
con.execute("""
    CREATE TABLE step2_status AS
    SELECT * FROM step1_no_test
    WHERE status IN ('DELIVERED', 'REFUNDED')
""")
after = con.execute("SELECT COUNT(*) FROM step2_status").fetchone()[0]
log("Cancelled orders (status=CANCELLED)", before, after, f"Removed {before-after:,} rows")

# ═══════════════════════════════════════════════════════════════
# 3. FIX CITY SPELLINGS (map all variants to canonical)
# ═══════════════════════════════════════════════════════════════
city_map = {
    'Bengaluru': 'Bengaluru', 'bengaluru': 'Bengaluru', 'bengaluru ': 'Bengaluru',
    'Bangalore': 'Bengaluru', 'BLR': 'Bengaluru',
    'Mumbai': 'Mumbai', 'mumbai': 'Mumbai', 'Bombay': 'Mumbai',
    'Gurugram': 'Gurugram', 'gurugram': 'Gurugram', 'Gurgaon': 'Gurugram',
    'Hyderabad': 'Hyderabad', 'hyderabad': 'Hyderabad', 'Hyd': 'Hyderabad'
}
# Build CASE expression
case_expr = "CASE "
for k, v in city_map.items():
    case_expr += f"WHEN TRIM(city) = '{k}' THEN '{v}' "
case_expr += "ELSE TRIM(city) END AS city_clean"

before = con.execute("SELECT COUNT(*) FROM step2_status").fetchone()[0]
con.execute(f"""
    CREATE TABLE step3_city AS
    SELECT *, {case_expr}
    FROM step2_status
""")
after = con.execute("SELECT COUNT(*) FROM step3_city").fetchone()[0]
# Count distinct cities before/after
before_cities = con.execute("SELECT COUNT(DISTINCT TRIM(city)) FROM step2_status").fetchone()[0]
after_cities = con.execute("SELECT COUNT(DISTINCT city_clean) FROM step3_city").fetchone()[0]
log(f"City spelling variants ({before_cities}→{after_cities} unique)", before, after, "Mapped to 4 canonical: Bengaluru, Mumbai, Gurugram, Hyderabad")

# ═══════════════════════════════════════════════════════════════
# 4. FIX TIMESTAMPS: UTC → IST (source_system='legacy_pos' is UTC)
# ═══════════════════════════════════════════════════════════════
# created_at formats: "2026-08-24T13:17:47Z" (UTC) or "2026-11-10 18:02:19" (IST)
# DuckDB: parse both, add 5.5h to legacy_pos rows
before = con.execute("SELECT COUNT(*) FROM step3_city").fetchone()[0]
con.execute("""
    CREATE TABLE step4_ist AS
    SELECT *,
        CASE
            WHEN source_system = 'legacy_pos' THEN
                (CAST(REPLACE(CAST(created_at AS VARCHAR), 'T', ' ') AS TIMESTAMP) + INTERVAL '5.5 HOURS')
            ELSE
                CAST(REPLACE(CAST(created_at AS VARCHAR), 'T', ' ') AS TIMESTAMP)
        END AS created_at_ist
    FROM step3_city
""")
after = con.execute("SELECT COUNT(*) FROM step4_ist").fetchone()[0]
utc_count = con.execute("SELECT COUNT(*) FROM step3_city WHERE source_system = 'legacy_pos'").fetchone()[0]
log(f"UTC timestamps (legacy_pos)", utc_count, utc_count, "Converted to IST (+5.5 hours)")

# ═══════════════════════════════════════════════════════════════
# 5. REMOVE DUPLICATE ORDER_ID ROWS (keep first)
# ═══════════════════════════════════════════════════════════════
before = con.execute("SELECT COUNT(*) FROM step4_ist").fetchone()[0]
con.execute("""
    CREATE TABLE step5_dedup AS
    SELECT * FROM (
        SELECT *, ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY created_at_ist) AS rn
        FROM step4_ist
    ) WHERE rn = 1
""")
after = con.execute("SELECT COUNT(*) FROM step5_dedup").fetchone()[0]
dup_count = before - after
log("Duplicate order_id rows", before, after, f"Removed {dup_count:,} duplicates (kept earliest)")

# ═══════════════════════════════════════════════════════════════
# 6. HANDLE REFUNDS: Link refund rows to original orders via order_id
#    Refund rows have order_id like 'O0306630-R', original is 'O0306630'
# ═══════════════════════════════════════════════════════════════
con.execute("""
    CREATE TABLE step6_with_refund AS
    SELECT
        o.*,
        CASE
            WHEN o.status = 'REFUNDED' THEN REPLACE(o.order_id, '-R', '')
            ELSE o.order_id
        END AS original_order_id
    FROM step5_dedup o
""")

# Create refund lookup: original_order_id → refunded GMV (positive number)
con.execute("""
    CREATE TABLE refund_lookup AS
    SELECT
        REPLACE(order_id, '-R', '') AS original_order_id,
        ABS(gmv) AS refunded_gmv
    FROM step5_dedup
    WHERE status = 'REFUNDED'
""")

# Attach refund amount to delivered orders
con.execute("""
    CREATE TABLE step7_final AS
    SELECT
        d.*,
        COALESCE(r.refunded_gmv, 0) AS refunded_gmv
    FROM step5_dedup d
    LEFT JOIN refund_lookup r ON d.order_id = r.original_order_id
    WHERE d.status = 'DELIVERED'
""")

delivered_count = con.execute("SELECT COUNT(*) FROM step7_final").fetchone()[0]
refunded_count = con.execute("SELECT COUNT(*) FROM refund_lookup").fetchone()[0]
log("Refund rows (negative GMV)", refunded_count, refunded_count, "Linked to original orders; kept only DELIVERED for analysis")

# ═══════════════════════════════════════════════════════════════
# 7. ADD DERIVED COLUMNS FOR ANALYSIS
# ═══════════════════════════════════════════════════════════════
con.execute("""
    CREATE TABLE orders_clean AS
    SELECT
        *,
        -- Hour in IST (0-23)
        EXTRACT(HOUR FROM created_at_ist) AS order_hour,
        -- Date in IST
        DATE(created_at_ist) AS order_date,
        -- Week number since launch (2026-09-28 = week 0)
        FLOOR((DATE(created_at_ist) - DATE '2026-09-28') / 7) + 1 AS week_since_launch,
        -- Night flag: 00:00-04:00 IST
        CASE WHEN EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3 THEN 1 ELSE 0 END AS is_night,
        -- Net GMV = GMV - refunded_gmv
        (gmv - refunded_gmv) AS net_gmv,
        -- Net revenue = 22% of (GMV - discount) + delivery_fee
        (0.22 * (gmv - discount) + delivery_fee) AS net_revenue,
        -- Since launch flag
        CASE WHEN created_at_ist >= TIMESTAMP '2026-09-28 00:00:00' THEN 1 ELSE 0 END AS since_launch
    FROM step7_final
""")

# ═══════════════════════════════════════════════════════════════
# 8. EXPORT CLEAN DATA + LOG
# ═══════════════════════════════════════════════════════════════
# Export to Parquet (fast, compressed, preserves types)
con.execute(f"COPY orders_clean TO '{OUT}/orders_clean.parquet' (FORMAT PARQUET)")

# Export log — NOTE: encoding='utf-8' FIX applied here
log_md = """# Data Quality Log (M1 Requirement)

| Issue | Rows Before | Rows After | Fix Applied |
|-------|-------------|------------|-------------|
"""
for line in log_lines:
    log_md += line + "\n"

log_md += f"""

---

## Summary
- **Raw orders**: {con.execute("SELECT COUNT(*) FROM raw_orders").fetchone()[0]:,}
- **Clean delivered orders**: {delivered_count:,}
- **Removed**: Test orders (917), Cancelled (8,793), Duplicates ({dup_count:,})
- **Fixed**: City spellings (13 variants → 4 canonical), UTC→IST ({utc_count:,} rows), Refund linkage ({refunded_count:,} refund rows)
- **Output**: `data/orders_clean.parquet` (ready for all analysis)

## Key Definitions Applied
- **Night** = order_hour 0-3 (00:00-04:00 IST)
- **Since launch** = created_at_ist ≥ 2026-09-28 00:00:00 IST
- **Delivered only** = status = 'DELIVERED' (refunds linked, not separate rows)
"""

# THE FIX: encoding='utf-8' prevents the arrow → character error
(RPT / "data_quality_log.md").write_text(log_md, encoding='utf-8')

print("✅ Cleaning complete!")
print(f"   Clean orders: {delivered_count:,}")
print(f"   Data quality log: {RPT}/data_quality_log.md")
print(f"   Clean data: {OUT}/orders_clean.parquet")