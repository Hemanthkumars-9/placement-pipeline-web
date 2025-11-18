import sys, os, pandas as pd, hashlib, uuid, traceback

FP_FILE = "attendance_fingerprints.csv"
ATT_FILE = "attendance_log.csv"
REV_FILE = "review_unmatched.csv"

def load_fp_map():
    if not os.path.exists(FP_FILE): return {}
    df = pd.read_csv(FP_FILE, dtype=str).fillna('')
    if 'fingerprint' not in df.columns or 'attendance_id' not in df.columns:
        return {}
    return dict(zip(df['fingerprint'], df['attendance_id']))

def save_fp_map(m):
    pd.DataFrame([{'fingerprint':k,'attendance_id':v} for k,v in m.items()]).to_csv(FP_FILE, index=False)

def resolve_fp(fp, student_id):
    try:
        fp_map = load_fp_map()
        # case 1: fingerprint maps to an attendance row
        if fp in fp_map:
            aid = fp_map[fp]
            if os.path.exists(ATT_FILE):
                att = pd.read_csv(ATT_FILE, dtype=str).fillna('')
                idx = att[att['attendance_id'] == aid].index
                if len(idx) > 0:
                    att.loc[idx, 'student_id'] = student_id
                    att.to_csv(ATT_FILE, index=False)
                    print("Updated attendance row with attendance_id:", aid)
                else:
                    print("Fingerprint mapped to attendance_id but row absent. Will try to create it from review file.")
                    # fallthrough to try create
            # if row missing, try to create from review_unmatched
        # case 2: fingerprint not mapped yet — try to find in review_unmatched
        if os.path.exists(REV_FILE):
            rev = pd.read_csv(REV_FILE, dtype=str).fillna('')
            row = rev[rev['fingerprint'] == fp]
            if not row.empty:
                r = row.iloc[0].to_dict()
                new_aid = fp_map.get(fp, str(uuid.uuid4()))
                new_att = {
                    'attendance_id': new_aid,
                    'event_name': (r.get('company_or_organizer','') + ' ' + r.get('event_type','')).strip(),
                    'event_date': r.get('event_date',''),
                    'company_or_organizer': r.get('company_or_organizer',''),
                    'event_type': r.get('event_type',''),
                    'raw_name': r.get('raw_name',''),
                    'raw_email': r.get('raw_email',''),
                    'student_id': student_id,
                    'attendance_status': 'Attended',
                    'result': r.get('result',''),
                    'lpa': r.get('lpa',''),
                    'matched': True,
                    'match_score': ''
                }
                # append to attendance_log
                if os.path.exists(ATT_FILE):
                    att = pd.read_csv(ATT_FILE, dtype=str).fillna('')
                    att = pd.concat([att, pd.DataFrame([new_att])], ignore_index=True)
                else:
                    att = pd.DataFrame([new_att])
                att.to_csv(ATT_FILE, index=False)
                # update fp map
                fp_map[fp] = new_aid
                save_fp_map(fp_map)
                # remove from review_unmatched
                rev = rev[rev['fingerprint'] != fp]
                rev.to_csv(REV_FILE, index=False)
                print("Created attendance row and removed review entry. attendance_id:", new_aid)
                return True
        # final attempt: if fp was mapped earlier but attendance row existed and was updated, we already returned above
        print("Could not find fingerprint in fingerprint map or review_unmatched.")
        return False
    except Exception as e:
        print("Exception in resolver:", e)
        print(traceback.format_exc())
        return False

if __name__ == '__main__':
    if len(sys.argv) != 3:
        print("Usage: python resolve_fp.py <FINGERPRINT> <STUDENT_ID>")
        sys.exit(2)
    fingerprint = sys.argv[1].strip()
    sid = sys.argv[2].strip()
    ok = resolve_fp(fingerprint, sid)
    print("OK" if ok else "FAILED")
