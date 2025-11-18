import pandas as pd
import os
import uuid
import hashlib
import traceback
from rapidfuzz import process, fuzz

MASTER_FILE = 'students_master.csv'
OUTPUT_ATTENDANCE = 'attendance_log.csv'
OUTPUT_FP = 'attendance_fingerprints.csv'
OUTPUT_REVIEW = 'review_unmatched.csv'
ERROR_LOG = 'error.log'

FUZZY_THRESHOLD_ACCEPT = 92

def _log_error(msg):
    with open(ERROR_LOG, 'a', encoding='utf-8') as fh:
        fh.write(msg + "\n")

def _fingerprint_from_rowdict(row):
    parts = [
        (row.get('name') or '').strip().lower(),
        (row.get('email') or '').strip().lower(),
        (row.get('company_or_organizer') or '').strip().lower(),
        (row.get('event_type') or '').strip().lower(),
        (row.get('event_date') or '').strip().lower(),
        (row.get('result') or '').strip().lower(),
        str(row.get('lpa') or '').strip().lower()
    ]
    s = '||'.join(parts)
    return hashlib.sha1(s.encode('utf-8')).hexdigest()

def row_fingerprint_series(row):
    return _fingerprint_from_rowdict(row)

def load_master_df():
    if not os.path.exists(MASTER_FILE):
        raise FileNotFoundError('students_master.csv not found in project folder.')
    m = pd.read_csv(MASTER_FILE, dtype=str).fillna('')
    if 'email' in m.columns:
        m['email_norm'] = m['email'].str.strip().str.lower()
    else:
        m['email_norm'] = ''
    if 'name' in m.columns:
        m['name_norm'] = m['name'].str.strip().str.lower()
    else:
        m['name_norm'] = ''
    return m

def load_fp_map():
    if not os.path.exists(OUTPUT_FP):
        return {}
    try:
        df = pd.read_csv(OUTPUT_FP, dtype=str).fillna('')
        if 'fingerprint' not in df.columns or 'attendance_id' not in df.columns:
            return {}
        return dict(zip(df['fingerprint'], df['attendance_id']))
    except Exception as e:
        _log_error("load_fp_map error:\\n" + traceback.format_exc())
        return {}

def save_fp_map(fp_map):
    try:
        df = pd.DataFrame([{'fingerprint': k, 'attendance_id': v} for k, v in fp_map.items()])
        df.to_csv(OUTPUT_FP, index=False)
    except Exception:
        _log_error("save_fp_map error:\\n" + traceback.format_exc())

def idempotent_merge(incoming_path, event_name=None):
    master = load_master_df()
    inc = pd.read_csv(incoming_path, dtype=str).fillna('')
    fp_map = load_fp_map()
    existing_fp = set(fp_map.keys())

    master_index_by_email = {e: sid for e, sid in zip(master.get('email_norm',[]), master.get('student_id',[])) if e}
    master_names = master.get('name_norm', []).tolist() if 'name_norm' in master else []
    master_ids = master.get('student_id', []).tolist() if 'student_id' in master else []

    new_rows = []
    suggestions = []
    added_fp = {}

    for _, r in inc.iterrows():
        try:
            fp = row_fingerprint_series(r)
            if fp in existing_fp:
                continue

            raw_name = r.get('name','')
            raw_email = (r.get('email','') or '').strip().lower()
            incoming_student_id = (r.get('student_id','') or '').strip()
            company = r.get('company_or_organizer','')
            event_type = r.get('event_type','')
            event_date = r.get('event_date','')
            result = r.get('result','')
            lpa = r.get('lpa','')
            attendance_status = r.get('attendance_status','Attended')

            matched = False
            matched_id = ''
            match_score = ''

            if incoming_student_id and incoming_student_id in set(master.get('student_id', [])):
                matched = True
                matched_id = incoming_student_id

            if not matched and raw_email:
                mid = master_index_by_email.get(raw_email)
                if mid:
                    matched = True
                    matched_id = mid

            if not matched and raw_name and master_names:
                choice = process.extractOne(raw_name.strip().lower(), master_names, scorer=fuzz.token_sort_ratio)
                if choice:
                    cand_name, score, idx = choice
                    match_score = int(score)
                    if score >= FUZZY_THRESHOLD_ACCEPT:
                        matched = True
                        matched_id = master_ids[idx]

            attendance_id = str(uuid.uuid4())
            new_rows.append({
                'attendance_id': attendance_id,
                'event_name': (company + ' ' + event_type).strip(),
                'event_date': event_date,
                'company_or_organizer': company,
                'event_type': event_type,
                'raw_name': raw_name,
                'raw_email': raw_email,
                'student_id': matched_id,
                'attendance_status': attendance_status,
                'result': result,
                'lpa': lpa,
                'matched': matched,
                'match_score': match_score
            })

            if not matched:
                suggestions.append({
                    'fingerprint': fp,
                    'raw_name': raw_name,
                    'raw_email': raw_email,
                    'company_or_organizer': company,
                    'event_type': event_type,
                    'result': result,
                    'lpa': lpa
                })

            added_fp[fp] = attendance_id
        except Exception:
            _log_error("idempotent_merge row error:\\n" + traceback.format_exc())
            continue

    if new_rows:
        try:
            att_df = pd.DataFrame(new_rows)
            if os.path.exists(OUTPUT_ATTENDANCE):
                existing = pd.read_csv(OUTPUT_ATTENDANCE, dtype=str).fillna('')
                combined = pd.concat([existing, att_df], ignore_index=True)
                combined.to_csv(OUTPUT_ATTENDANCE, index=False)
            else:
                att_df.to_csv(OUTPUT_ATTENDANCE, index=False)
        except Exception:
            _log_error("idempotent_merge write attendance error:\\n" + traceback.format_exc())

    try:
        fp_map.update(added_fp)
        save_fp_map(fp_map)
    except Exception:
        _log_error("idempotent_merge save_fp_map error:\\n" + traceback.format_exc())

    try:
        pd.DataFrame(suggestions).to_csv(OUTPUT_REVIEW, index=False)
    except Exception:
        _log_error("idempotent_merge write review error:\\n" + traceback.format_exc())

    return len(new_rows)

def list_unmatched():
    if not os.path.exists(OUTPUT_REVIEW):
        return []
    try:
        df = pd.read_csv(OUTPUT_REVIEW, dtype=str).fillna('')
        return df.to_dict(orient='records')
    except Exception:
        _log_error("list_unmatched error:\\n" + traceback.format_exc())
        return []

def list_students():
    try:
        m = load_master_df()
        cols = [c for c in ['student_id','name','email','class_id'] if c in m.columns]
        return m[cols].to_dict(orient='records')
    except Exception:
        _log_error("list_students error:\\n" + traceback.format_exc())
        return []

def resolve_unmatched_row(fingerprint, student_id):
    """
    Map an unmatched fingerprint to a student_id and update attendance_log and review_unmatched.
    Returns True on success, False on failure.
    """
    try:
        fp_map = load_fp_map()

        # If fingerprint maps to an attendance_id, update that attendance row if present
        if fingerprint in fp_map:
            attendance_id = fp_map[fingerprint]
            if os.path.exists(OUTPUT_ATTENDANCE):
                att = pd.read_csv(OUTPUT_ATTENDANCE, dtype=str).fillna('')
                idx = att[att['attendance_id'] == attendance_id].index
                if len(idx) > 0:
                    att.loc[idx, 'student_id'] = student_id
                    att.to_csv(OUTPUT_ATTENDANCE, index=False)
                else:
                    # attendance id not present: create a new attendance row using data from review_unmatched if available
                    try:
                        rev = pd.read_csv(OUTPUT_REVIEW, dtype=str).fillna('')
                        row = rev[rev['fingerprint'] == fingerprint]
                        if not row.empty:
                            r = row.iloc[0].to_dict()
                            new_att = {
                                'attendance_id': attendance_id,
                                'event_name': r.get('company_or_organizer','') + ' ' + r.get('event_type',''),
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
                            # append
                            if os.path.exists(OUTPUT_ATTENDANCE):
                                existing = pd.read_csv(OUTPUT_ATTENDANCE, dtype=str).fillna('')
                                existing = existing.append(new_att, ignore_index=True)
                                existing.to_csv(OUTPUT_ATTENDANCE, index=False)
                            else:
                                pd.DataFrame([new_att]).to_csv(OUTPUT_ATTENDANCE, index=False)
                    except Exception:
                        _log_error("resolve_unmatched_row: failed to create attendance row from review file:\\n" + traceback.format_exc())
            # remove from review_unmatched if present
            if os.path.exists(OUTPUT_REVIEW):
                try:
                    rev = pd.read_csv(OUTPUT_REVIEW, dtype=str).fillna('')
                    rev = rev[rev['fingerprint'] != fingerprint]
                    rev.to_csv(OUTPUT_REVIEW, index=False)
                except Exception:
                    _log_error("resolve_unmatched_row: failed to remove entry from review_unmatched:\\n" + traceback.format_exc())
            return True

        # If fingerprint is not in fp_map, try to find it in review_unmatched and create mapping + attendance row
        if os.path.exists(OUTPUT_REVIEW):
            rev = pd.read_csv(OUTPUT_REVIEW, dtype=str).fillna('')
            row = rev[rev['fingerprint'] == fingerprint]
            if not row.empty:
                r = row.iloc[0].to_dict()
                # generate a new attendance_id and append attendance
                attendance_id = str(uuid.uuid4())
                new_att = {
                    'attendance_id': attendance_id,
                    'event_name': r.get('company_or_organizer','') + ' ' + r.get('event_type',''),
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
                try:
                    if os.path.exists(OUTPUT_ATTENDANCE):
                        existing = pd.read_csv(OUTPUT_ATTENDANCE, dtype=str).fillna('')
                        existing = existing.append(new_att, ignore_index=True)
                        existing.to_csv(OUTPUT_ATTENDANCE, index=False)
                    else:
                        pd.DataFrame([new_att]).to_csv(OUTPUT_ATTENDANCE, index=False)
                except Exception:
                    _log_error("resolve_unmatched_row: failed to append new attendance row:\\n" + traceback.format_exc())
                # update fp map and remove from review
                fp_map = load_fp_map()
                fp_map[fingerprint] = attendance_id
                save_fp_map(fp_map)
                try:
                    rev = rev[rev['fingerprint'] != fingerprint]
                    rev.to_csv(OUTPUT_REVIEW, index=False)
                except Exception:
                    _log_error("resolve_unmatched_row: failed to remove entry from review_unmatched after creating attendance:\\n" + traceback.format_exc())
                return True

        # nothing found to resolve
        return False

    except Exception:
        _log_error("resolve_unmatched_row unexpected error:\\n" + traceback.format_exc())
        return False

def class_summary(class_id):
    if not os.path.exists(OUTPUT_ATTENDANCE):
        return {'class_id': class_id, 'total_students': 0}
    att = pd.read_csv(OUTPUT_ATTENDANCE, dtype=str).fillna('')
    master = load_master_df()
    class_students = master[master['class_id'] == class_id] if 'class_id' in master.columns else master.iloc[0:0]
    total_students = len(class_students)

    merged = att.merge(master[['student_id','class_id']], on='student_id', how='left')
    merged = merged[merged['class_id'] == class_id]

    placed_rows = merged[(merged['event_type'].str.lower() == 'placement') & (merged['result'].str.lower() == 'selected')]
    placed_count = int(placed_rows['student_id'].nunique()) if not placed_rows.empty else 0

    intern_rows = merged[(merged['event_type'].str.lower() == 'internship') & (merged['result'].str.lower() == 'selected')]
    intern_count = int(intern_rows['student_id'].nunique()) if not intern_rows.empty else 0

    training_rows = merged[(merged['event_type'].str.lower() == 'training') & (merged['result'].str.lower().isin(['completed','passed','selected']))]
    trained_count = int(training_rows['student_id'].nunique()) if not training_rows.empty else 0

    not_placed = int(total_students - placed_count) if total_students >= 0 else 0

    placed_by_company = []
    if not placed_rows.empty:
        placed_by_company = placed_rows.groupby('company_or_organizer')['student_id'].nunique().reset_index().rename(columns={'student_id':'placed_count'}).sort_values('placed_count', ascending=False).to_dict(orient='records')

    avg_lpa = ''
    try:
        pl = placed_rows[placed_rows['lpa'].astype(str) != '']
        pl['lpa_num'] = pd.to_numeric(pl['lpa'], errors='coerce')
        m = pl['lpa_num'].mean()
        if not pd.isna(m):
            avg_lpa = round(float(m),2)
    except Exception:
        avg_lpa = ''

    return {
        'class_id': class_id,
        'total_students': int(total_students),
        'placed_count': placed_count,
        'intern_count': intern_count,
        'trained_count': trained_count,
        'not_placed_count': not_placed,
        'average_lpa_of_placed': avg_lpa,
        'placed_by_company': placed_by_company
    }
