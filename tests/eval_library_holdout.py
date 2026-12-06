"""One-pass natural-language evaluation; do not tune the app against this run."""
import argparse
import hashlib
import json
from itertools import permutations
from pathlib import Path
import sqlite3
import sys
import time
from datetime import datetime, timezone
from unittest.mock import patch
from tests.eval_set import results_match
from tests.library_holdout import CASES


def answer_projection(actual, expected):
    """Allow extra/reordered output columns, but never extra/missing/duplicate rows."""
    if actual is None or len(actual) != len(expected):
        return None
    if not expected:
        return []
    width = len(actual[0])
    if any(len(row) != width for row in actual):
        return None
    for columns in permutations(range(width), len(expected[0])):
        projected = [tuple(row[i] for i in columns) for row in actual]
        if results_match(projected, expected):
            return list(columns)
    return None


def pipeline_hash():
    return hashlib.sha256(Path('core/text_to_sql.py').read_bytes() +
                          Path('core/structured_output.py').read_bytes()).hexdigest()


def main(delay=12):
    if delay < 0:
        raise ValueError('Delay must be non-negative')
    import core.text_to_sql as tsql
    source = Path('data/library_demo.db').resolve()
    original_path = tsql.DB_PATH
    report = {
        'evaluation': 'library_natural_questions_v1',
        'started_at_utc': datetime.now(timezone.utc).isoformat(),
        'database_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'pipeline_sha256': pipeline_hash(),
        'question_set_sha256': hashlib.sha256(Path('tests/library_holdout.py').read_bytes()).hexdigest(),
        'model': tsql.llm.model_name, 'temperature': tsql.llm.temperature,
        'max_query_retries': 2, 'format_retries': 2, 'delay_seconds': delay,
        'scope': '20 new standalone questions; library schema previously used for five demo questions. Not an official benchmark or a completely unseen database.',
        'scoring': 'Compare answer fields using one consistent column projection across all rows. Extra columns and column order allowed; row count and duplicates must match. Numeric absolute tolerance 0.005001. No row ordering required.',
        'cases': [],
    }
    folder = Path('tests/results') / ('library_holdout_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
    folder.mkdir(parents=True)
    frozen = []
    conn = sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)
    try:
        for key, question, sql in CASES:
            frozen.append({'key': key, 'question': question, 'reference_sql': sql,
                           'expected': conn.execute(sql).fetchall()})
    finally:
        conn.close()
    # Freeze questions and expected answers before the first model request.
    snapshot = json.dumps(frozen, indent=2).encode('utf-8')
    (folder / 'frozen_cases.json').write_bytes(snapshot)
    report['frozen_cases_sha256'] = hashlib.sha256(snapshot).hexdigest()
    attempts = []

    def read_only(sql):
        attempt = {'sql': sql}
        attempts.append(attempt)
        conn = sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)
        try:
            conn.execute('PRAGMA query_only = ON')
            cursor = conn.execute(sql)
            columns = [d[0] for d in cursor.description] if cursor.description else []
            rows = cursor.fetchall()
            attempt.update(columns=columns, rows=rows)
            return columns, rows
        except Exception as error:
            attempt['error'] = str(error)
            raise
        finally:
            conn.close()

    try:
        tsql.load_database(str(source))
        with patch.object(tsql, 'run_query_with_columns', side_effect=read_only):
            for index, case in enumerate(frozen, 1):
                attempts = []
                started = time.perf_counter()
                try:
                    outcome = tsql.execute_read_with_retry(case['question'], max_retries=2)
                except Exception as error:
                    outcome = {'status': 'error', 'reason': str(error)}
                projection = answer_projection(outcome.get('rows'), case['expected']) if outcome['status']=='success' else None
                correct = projection is not None
                generation = outcome.get('generation_attempts', [])
                first = bool(attempts) and answer_projection(attempts[0].get('rows'), case['expected']) is not None
                first = first and bool(generation) and generation[0]['status']=='success' and not outcome.get('correction_errors')
                report['cases'].append({**case, 'outcome': outcome, 'attempts': attempts,
                    'matched_columns': projection, 'first_correct': first, 'final_correct': correct,
                    'elapsed_seconds': round(time.perf_counter()-started, 3)})
                (folder/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
                print(f"[{index}/{len(frozen)}] {'PASS' if correct else 'FAIL'} {case['key']}",flush=True)
                if not correct:
                    print(outcome.get('reason','Result does not match reference answer'),flush=True)
                if index < len(frozen):
                    time.sleep(delay)
    finally:
        tsql.db._engine.dispose()
        tsql.load_database(original_path)
    assert pipeline_hash()==report['pipeline_sha256'], 'Pipeline changed during evaluation'
    assert hashlib.sha256(source.read_bytes()).hexdigest()==report['database_sha256'], 'Database changed'
    records = report['cases']
    total = len(frozen)
    def metric(n,d):
        return {'correct': n, 'total': d, 'percentage': round(100*n/d,2) if d else None}
    format_cases = [c for c in records if c['outcome'].get('generation_attempts') and c['outcome']['generation_attempts'][0]['status']=='format_error']
    execution_cases = [c for c in records if c['attempts'] and 'error' in c['attempts'][0]]
    report['metrics'] = {
        'first_attempt_accuracy': metric(sum(c['first_correct'] for c in records), total),
        'final_result_accuracy': metric(sum(c['final_correct'] for c in records), total),
        'execution_success': metric(sum(c['outcome']['status']=='success' for c in records),total),
        'format_retry_recovery': metric(sum(c['final_correct'] for c in format_cases),len(format_cases)),
        'sql_retry_recovery': metric(sum(c['final_correct'] for c in execution_cases),len(execution_cases)),
    }
    report['pipeline_and_database_unchanged'] = True
    (folder/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report['metrics'],indent=2),flush=True)
    print('Report:',folder/'report.json',flush=True)


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8',errors='replace')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--delay',type=float,default=12)
    main(parser.parse_args().delay)
