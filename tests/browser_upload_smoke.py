"""Live browser upload smoke test. Requires Playwright and installed Edge.
Uses a separate Streamlit process and temporary conversation history.
"""
import hashlib
import argparse
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from contextlib import closing
from urllib.request import urlopen

# Optional temporary dependency installation used for this local browser check.
temporary_dependencies = Path(tempfile.gettempdir()) / 'askyourdb-browser-deps'
if temporary_dependencies.exists():
    sys.path.insert(0, str(temporary_dependencies))
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / 'tests' / 'results' / ('browser_upload_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ'))
QUESTIONS = [
    ('How many books are there?', [['12']]),
    ('Which members have never borrowed a book?', [['Ananya Bose'], ['Rohan Mehta']]),
    ('Which books have never been borrowed?', [['Letters from Pune'], ['The Forgotten Atlas']]),
    ('How many loans have not been returned?', [['4']]),
    ('Which books were borrowed the most?', [['Python Foundations'], ['SQL Made Simple']]),
]


def latest_exchange(path, previous_count):
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        with closing(sqlite3.connect(path)) as conn:
            count = conn.execute('SELECT COUNT(*) FROM conversation_log').fetchone()[0]
            if count > previous_count:
                return conn.execute('SELECT question, sql, summary FROM conversation_log ORDER BY id DESC LIMIT 1').fetchone()
        time.sleep(0.25)
    raise TimeoutError('The app did not finish the question within 180 seconds')


def main(delay=0.0):
    if delay < 0:
        raise ValueError('Delay must be non-negative')
    ARTIFACTS.mkdir(parents=True)
    report = {'steps': [], 'questions': [], 'started_at_utc': datetime.now(timezone.utc).isoformat()}
    fingerprints = {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                    for name in ('data/ecommerce.db', 'data/library_demo.db', 'conversation_history.db')}
    server = None
    page = None
    with tempfile.TemporaryDirectory(prefix='askyourdb-browser-') as folder:
        runtime = Path(folder)
        history = runtime / 'history.db'
        wrapper = runtime / 'app.py'
        wrapper.write_text(
            'import sys, runpy\n'
            f'sys.path.insert(0, {str(ROOT)!r})\n'
            'import core.conversation_store as store\n'
            f'store.HISTORY_DB_PATH = {str(history)!r}\n'
            f'runpy.run_path({str(ROOT / "app.py")!r}, run_name="__main__")\n', encoding='utf-8')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        env = os.environ.copy()
        env['PYTHONIOENCODING'] = 'utf-8'
        with (ARTIFACTS / 'server.log').open('w', encoding='utf-8') as log:
            server = subprocess.Popen([
                sys.executable, '-m', 'streamlit', 'run', str(wrapper),
                '--server.headless=true', '--server.address=127.0.0.1',
                f'--server.port={port}', '--server.fileWatcherType=none',
                '--browser.gatherUsageStats=false',
            ], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(channel='msedge', headless=True)
                    page = browser.new_page(viewport={'width': 1440, 'height': 1100})
                    try:
                        deadline = time.monotonic() + 60
                        while True:
                            try:
                                with urlopen(f'http://127.0.0.1:{port}/_stcore/health', timeout=2) as response:
                                    if response.status == 200:
                                        break
                            except Exception:
                                if time.monotonic() >= deadline:
                                    raise TimeoutError('Streamlit did not start')
                                time.sleep(0.5)
                        page.goto(f'http://127.0.0.1:{port}', wait_until='domcontentloaded')
                        expect(page.get_by_role('tab', name='Upload DB', exact=True)).to_be_visible(timeout=90000)
                        page.get_by_role('tab', name='Upload DB', exact=True).click()
                        page.locator('input[type=file]').set_input_files(str(ROOT / 'data/library_demo.db'))
                        load = page.get_by_role('button', name=re.compile("Load 'library_demo.db'"))
                        expect(load).to_be_visible(timeout=30000)
                        load.click()
                        expect(page.get_by_text('Currently connected to: library_demo.db', exact=True)).to_be_visible(timeout=60000)
                        report['steps'].append('Uploaded library_demo.db via browser file input and Load button')
                        page.screenshot(path=str(ARTIFACTS / '01-uploaded.png'), full_page=True)
                        print('PASS: browser upload and active database indicator', flush=True)

                        page.get_by_role('tab', name='Schema', exact=True).click()
                        for table in ('authors', 'books', 'members', 'loans'):
                            expect(page.get_by_text(re.compile(r'^.* ' + table + r'$'))).to_be_visible()
                        report['steps'].append('Schema tab displays authors, books, members, loans')
                        page.screenshot(path=str(ARTIFACTS / '02-library-schema.png'), full_page=True)
                        print('PASS: library schema displayed', flush=True)
                        page.get_by_role('tab', name='Assistant', exact=True).click()

                        for index, (question, expected) in enumerate(QUESTIONS, 1):
                            time.sleep(delay)
                            with closing(sqlite3.connect(history)) as conn:
                                count = conn.execute('SELECT COUNT(*) FROM conversation_log').fetchone()[0]
                            chat = page.get_by_test_id('stChatInputTextArea')
                            expect(chat).to_be_enabled(timeout=30000)
                            chat.fill(question)
                            chat.press('Enter')
                            q, sql, summary = latest_exchange(history, count)
                            expect(page.locator('.query-code')).to_have_text(sql, timeout=30000)
                            expect(chat).to_be_enabled(timeout=30000)
                            rows = page.locator('.dark-table tbody tr').evaluate_all(
                                '(rows) => rows.map(row => Array.from(row.querySelectorAll("td"), cell => cell.textContent))')
                            passed = len(rows) == len(expected) and all(
                                any(all(value in actual for value in wanted) for actual in rows) for wanted in expected)
                            record = {'question': q, 'sql': sql, 'summary': summary, 'displayed_rows': rows,
                                      'expected_values': expected, 'passed': passed}
                            report['questions'].append(record)
                            page.screenshot(path=str(ARTIFACTS / f'question-{index}.png'), full_page=True)
                            print(f"{'PASS' if passed else 'FAIL'}: {question} -> {rows}", flush=True)
                            (ARTIFACTS / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')

                        page.get_by_role('tab', name='Upload DB', exact=True).click()
                        page.get_by_role('button', name=re.compile('Reset to sample DB')).click()
                        expect(page.get_by_text('Currently connected to: ecommerce.db (sample)', exact=True)).to_be_visible(timeout=30000)
                        page.get_by_role('tab', name='Schema', exact=True).click()
                        expect(page.get_by_text(re.compile(r'^.* customers$'))).to_be_visible(timeout=30000)
                        page.get_by_role('tab', name='Assistant', exact=True).click()
                        expect(page.get_by_test_id('stChatMessage')).to_have_count(0)
                        report['steps'].append('Reset restored e-commerce schema and separate sample history')
                        page.screenshot(path=str(ARTIFACTS / '03-reset.png'), full_page=True)
                        print('PASS: reset to sample database and history isolation', flush=True)
                    except Exception as error:
                        report['error'] = str(error)
                        page.screenshot(path=str(ARTIFACTS / 'failure.png'), full_page=True)
                        (ARTIFACTS / 'page-text.txt').write_text(page.locator('body').inner_text(), encoding='utf-8')
                        raise
                    finally:
                        browser.close()
            finally:
                server.terminate()
                try:
                    server.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=10)
                report['original_files_unchanged'] = all(
                    hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
                    for name, digest in fingerprints.items())
                (ARTIFACTS / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
                print(f'Report: {ARTIFACTS / "report.json"}', flush=True)
    assert report['original_files_unchanged']
    assert all(case['passed'] for case in report['questions']), 'One or more live answers did not match'


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--delay', type=float, default=0.0,
                        help='Seconds before each question to avoid provider rate limits')
    main(parser.parse_args().delay)
