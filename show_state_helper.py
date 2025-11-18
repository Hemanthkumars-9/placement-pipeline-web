import pandas as pd, os, hashlib, json

REV="review_unmatched.csv"
FP="attendance_fingerprints.csv"

def safe_read_csv(p):
    if not os.path.exists(p):
        return None
    try:
        return pd.read_csv(p, dtype=str).fillna('')
    except Exception as e:
        print(f"ERROR reading {p}: {e}")
        return None

rev = safe_read_csv(REV)
fp = safe_read_csv(FP)

print("=== review_unmatched.csv ===")
if rev is None:
    print("(file missing)")
elif rev.empty:
    print("(file exists but EMPTY)")
else:
    # print with index so you can pick easily
    print(rev.to_string(index=False))

print("\n=== attendance_fingerprints.csv ===")
if fp is None:
    print("(file missing)")
elif fp.empty:
    print("(file exists but EMPTY)")
else:
    print(fp.to_string(index=False))

# Also print last 20 attendance_log rows to help correlate
att = safe_read_csv("attendance_log.csv")
print("\n=== attendance_log.csv (last 20 rows) ===")
if att is None:
    print("(attendance_log.csv missing)")
else:
    print(att.tail(20).to_string(index=False))
