# Data Quality Log (M1 Requirement)

| Issue | Rows Before | Rows After | Fix Applied |
|-------|-------------|------------|-------------|
| Test orders (is_test=True) | 917 | 339,332 | Removed 917 rows |
| Cancelled orders (status=CANCELLED) | 339,332 | 330,570 | Removed 8,762 rows |
| City spelling variants (13→4 unique) | 330,570 | 330,570 | Mapped to 4 canonical: Bengaluru, Mumbai, Gurugram, Hyderabad |
| UTC timestamps (legacy_pos) | 99,336 | 99,336 | Converted to IST (+5.5 hours) |
| Duplicate order_id rows | 330,570 | 326,986 | Removed 3,584 duplicates (kept earliest) |
| Refund rows (negative GMV) | 10,005 | 10,005 | Linked to original orders; kept only DELIVERED for analysis |


---

## Summary
- **Raw orders**: 340,249
- **Clean delivered orders**: 316,981
- **Removed**: Test orders (917), Cancelled (8,793), Duplicates (3,584)
- **Fixed**: City spellings (13 variants → 4 canonical), UTC→IST (99,336 rows), Refund linkage (10,005 refund rows)
- **Output**: `data/orders_clean.parquet` (ready for all analysis)

## Key Definitions Applied
- **Night** = order_hour 0-3 (00:00-04:00 IST)
- **Since launch** = created_at_ist ≥ 2026-09-28 00:00:00 IST
- **Delivered only** = status = 'DELIVERED' (refunds linked, not separate rows)
