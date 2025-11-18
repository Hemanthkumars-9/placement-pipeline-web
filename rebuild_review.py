import pandas as pd
import hashlib, sys, os

ATT = "attendance_log.csv"
OUT = "review_unmatched.csv"

if not os.path.exists(ATT):
    print("ERROR: attendance_log.csv not found")
    sys.exit(1)

df = pd.read_csv(ATT, dtype=str).fillna("")

# select rows where student_id is blank or null
unmatched = df[(df['student_id'].isna()) | (df['student_id'] == "")].copy()

if unmatched.empty:
    print("No unmatched rows found in attendance_log.csv. Writing empty review_unmatched.csv with headers.")
    # write empty file with headers
    cols = ['fingerprint','raw_name','raw_email','company_or_organizer','event_type','result','lpa','event_date']
    pd.DataFrame(columns=cols).to_csv(OUT, index=False)
    sys.exit(0)

def fingerprint_from_row(r):
    parts = [
        str(r.get('raw_name','')).strip().lower(),
        str(r.get('raw_email','')).strip().lower(),
        str(r.get('company_or_organizer','')).strip().lower(),
        str(r.get('event_type','')).strip().lower(),
        str(r.get('event_date','')).strip().lower(),
        str(r.get('result','')).strip().lower(),
        str(r.get('lpa','')).strip().lower()
    ]
    s = "||".join(parts)
    return hashlib.sha1(s.encode('utf-8')).hexdigest()

# ensure the attendance file has raw_name/raw_email columns; older versions may use 'raw_name' etc.
# if your attendance log uses 'raw_name' etc. we are fine. Otherwise map appropriate columns.
if 'raw_name' not in unmatched.columns:
    # try to fall back to 'name'
    if 'raw_name' not in unmatched.columns and 'raw_name' not in unmatched.columns:
        pass

rows = []
for _, r in unmatched.iterrows():
    fp = fingerprint_from_row(r)
    rows.append({
        'fingerprint': fp,
        'raw_name': r.get('raw_name',''),
        'raw_email': r.get('raw_email',''),
        'company_or_organizer': r.get('company_or_organizer',''),
        'event_type': r.get('event_type',''),
        'result': r.get('result',''),
        'lpa': r.get('lpa',''),
        'event_date': r.get('event_date','')
    })

out_df = pd.DataFrame(rows)
out_df.to_csv(OUT, index=False)
print("Wrote", OUT, "with", len(out_df), "rows")
