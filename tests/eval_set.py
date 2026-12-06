"""Result benchmark with explicit output contracts; run with python -m tests.eval_set."""
import json
import math
import sqlite3
import time
import hashlib
import sys
import argparse
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from tests.check_ground_truth import get_ground_truth
from core.structured_output import OUTPUT_METHOD, FORMAT_RETRIES


def cells_equal(a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(a, b, rel_tol=0, abs_tol=0.005001)
    return type(a) is type(b) and a == b


def results_match(actual, expected, ordered=False):
    """Compare full rows, preserve duplicates; numeric tolerance is half a cent."""
    if actual is None or len(actual) != len(expected):
        return False
    def row_equal(a, b):
        return len(a) == len(b) and all(cells_equal(x, y) for x, y in zip(a, b))
    if ordered:
        return all(row_equal(a, b) for a, b in zip(actual, expected))
    # Bipartite matching avoids ambiguous greedy matches near the tolerance boundary.
    matches = {}
    def assign(i, seen):
        for j, row in enumerate(expected):
            if j not in seen and row_equal(actual[i], row):
                seen.add(j)
                if j not in matches or assign(matches[j], seen):
                    matches[j] = i
                    return True
        return False
    return all(assign(i, set()) for i in range(len(actual)))


EVAL_CASES = [{'question': 'How many customers are there?', 'key': 'customer_count', 'ordered': False},
 {'question': 'How many products are there?', 'key': 'product_count', 'ordered': False},
 {'question': 'How many total orders are there?', 'key': 'order_count', 'ordered': False},
 {'question': 'Which customers have never placed an order? Return only customer names.',
  'key': 'customers_never_ordered',
  'ordered': False},
 {'question': 'Which products have never been ordered? Return only product names.',
  'key': 'products_never_ordered',
  'ordered': False},
 {'question': 'What is the best-selling product category by total revenue? Include all order '
              'statuses. Return only category names, including ties.',
  'key': 'best_selling_category',
  'ordered': False},
 {'question': 'What percentage of orders were cancelled? Return only the percentage, rounded to '
              'two decimal places.',
  'key': 'cancelled_order_percentage',
  'ordered': False},
 {'question': 'Which customer has placed the most orders? Return only customer names, including '
              'ties.',
  'key': 'top_ordering_customers',
  'ordered': False},
 {'question': 'How many customers spent more than the average customer? Compute the average over '
              'customers with order items only; include all order statuses. Return only the count.',
  'key': 'customers_above_average_spend',
  'ordered': False},
 {'question': 'How many customers have ordered from more than 3 different categories? Return only '
              'the count.',
  'key': 'customers_with_more_than_three_categories',
  'ordered': False},
 {'question': 'What percentage of total revenue comes from the top 10 customers? Include all order '
              'statuses. Select exactly ten customers by spend descending, breaking ties by '
              'customer_id ascending. Return only the percentage rounded to two decimals.',
  'key': 'top_ten_customer_revenue_percentage',
  'ordered': False},
 {'question': 'How many distinct months have at least one order?',
  'key': 'months_with_orders',
  'ordered': False},
 {'question': 'Which customers have never ordered anything from Electronics? Return only customer '
              'names.',
  'key': 'customers_never_ordered_electronics',
  'ordered': False},
 {'question': 'Kaunse customers ne kabhi Electronics category ka product order nahi kiya? Return '
              'only customer names.',
  'key': 'customers_never_ordered_electronics',
  'ordered': False},
 {'question': 'Show the top 3 customers in each city by total spend. Include all order statuses '
              'and only customers with order items. Use ROW_NUMBER ordered by spend descending '
              'then customer_id ascending within each city. Return city, customer_id, total_spend '
              'in that column order.',
  'key': 'top_three_by_city',
  'ordered': False},
 {'question': 'Show month-over-month change in order count for months with orders, compared with '
              'the previous available month. Return month as YYYY-MM, order_count, and absolute '
              'count change, in that column order, ordered by month ascending. The first change '
              'should be NULL.',
  'key': 'monthly_change',
  'ordered': True},
 {'question': "Show orders whose total value exceeds that customer's average order value. Include "
              'all statuses and only orders with items. Return only order_id.',
  'key': 'above_average_orders',
  'ordered': False},
 {'question': 'Rank products with order items by total revenue using RANK descending, including '
              'all order statuses. Return product_id, revenue, and rank in that column order for '
              'ranks 10 through 15.',
  'key': 'product_ranks',
  'ordered': False}]


EVAL_CASES.extend([
    {'question': 'How many orders have each status? Return status and order count, in that column order.',
     'key': 'orders_by_status', 'ordered': False},
    {'question': 'What is the total revenue from completed orders only? Use the prices recorded on order items. Return only the amount rounded to two decimals.',
     'key': 'completed_revenue', 'ordered': False},
    {'question': 'How many orders were placed in January 2026? Return only the count.',
     'key': 'january_2026_orders', 'ordered': False},
    {'question': 'Which products have the lowest listed price? Include all ties and return only product names.',
     'key': 'cheapest_products', 'ordered': False},
    {'question': 'What is the average total value of a completed order? Include only completed orders with items and use recorded item prices. Return only the amount rounded to two decimals.',
     'key': 'average_completed_order', 'ordered': False},
    {'question': 'Which customers have never placed a completed order? Include customers with no orders. Return only customer IDs.',
     'key': 'customers_without_completed_orders', 'ordered': False},
    {'question': 'How many units were ordered from each product category? Include all order statuses and categories with ordered items. Return category and total quantity, in that column order.',
     'key': 'units_by_category', 'ordered': False},
])


EVAL_CASES.extend([
    {'question': 'For each month with completed orders that have items, show completed-order revenue and the running total of that revenue through that month. Use recorded item prices. Return month as YYYY-MM, monthly revenue, and running revenue in that order, with amounts rounded to two decimals and months sorted oldest first.',
     'key': 'running_completed_revenue', 'ordered': True},
    {'question': 'Within each category, find products with the two highest distinct total revenue amounts, including all ties. Include all order statuses and only products with order items. Use recorded item prices. Return category, product ID, product revenue rounded to two decimals, and its percentage of all revenue in that category rounded to two decimals, in that order.',
     'key': 'category_top_two_revenue_share', 'ordered': False},
    {'question': 'Which customers bought the same product in at least two different completed orders? Count each order only once per product. Return customer ID, product ID, and number of distinct completed orders, in that order.',
     'key': 'repeat_product_buyers', 'ordered': False},
    {'question': 'Which customers placed orders in at least two consecutive calendar months? Include all order statuses, handle December followed by January as consecutive, and return each matching customer ID only once.',
     'key': 'consecutive_month_customers', 'ordered': False},
    {'question': "Which customers placed their second-ever order within 30 days of their first-ever order, including the same day and day 30? Include all order statuses. Order each customer's orders by order date, breaking same-date ties by order ID. Return customer ID, second order ID, and days between the first and second orders, in that order.",
     'key': 'second_order_within_thirty_days', 'ordered': False},
])


def run_eval(resume=None, delay=2.0):
    if delay < 0:
        raise ValueError('Delay must be non-negative')
    import core.text_to_sql as tsql

    source = Path(tsql.DB_PATH).resolve()
    expected = get_ground_truth(str(source))
    records = []
    attempts = []

    def read_only_query(sql):
        attempt = {"sql": sql}
        attempts.append(attempt)
        conn = sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
        try:
            conn.execute("PRAGMA query_only = ON")
            cursor = conn.execute(sql)
            columns = [item[0] for item in cursor.description] if cursor.description else []
            rows = cursor.fetchall()
            attempt.update(columns=columns, rows=rows)
            return columns, rows
        except Exception as exc:
            attempt["error"] = str(exc)
            raise
        finally:
            conn.close()

    report = {
        "benchmark_version": 4,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "database_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "model": tsql.llm.model_name,
        "temperature": tsql.llm.temperature,
        "max_retries": 2,
        "request_delay_seconds": delay,
        "output_method": OUTPUT_METHOD,
        "format_retries": FORMAT_RETRIES,
        "pipeline_sha256": hashlib.sha256(
            Path('core/text_to_sql.py').read_bytes() + Path('core/structured_output.py').read_bytes()
        ).hexdigest(),
        "numeric_absolute_tolerance": 0.005001,
        "scope": f"{len(EVAL_CASES)} standalone questions with explicit output contracts; no conversational or summary evaluation",
        "cases": records,
    }
    output = Path('tests/results')
    output.mkdir(exist_ok=True)
    report_path = output / ('evaluation_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '.json')
    if resume:
        report_path = Path(resume)
        saved = json.loads(report_path.read_text(encoding='utf-8'))
        for key in ('benchmark_version', 'database_sha256', 'model', 'temperature', 'max_retries',
                    'output_method', 'format_retries', 'pipeline_sha256'):
            if saved.get(key) != report[key]:
                raise ValueError(f'Cannot resume: {key} changed')
        if 'metrics' in saved:
            raise ValueError('This report is already complete')
        records = saved['cases']
        for case, record in zip(EVAL_CASES, records):
            if any(case[key] != record[key] for key in case):
                raise ValueError('Cannot resume: benchmark questions changed')
        report = saved
        print(f'Resuming after {len(records)} saved questions', flush=True)

    with patch.object(tsql, 'run_query_with_columns', side_effect=read_only_query):
        for index, case in enumerate(EVAL_CASES, 1):
            if index <= len(report['cases']) and resume:
                continue
            attempts = []
            start = time.perf_counter()
            try:
                outcome = tsql.execute_read_with_retry(case['question'], max_retries=2)
            except Exception as exc:
                outcome = {"status": "error", "reason": str(exc)}
            correct = outcome['status'] == 'success' and results_match(
                outcome['rows'], expected[case['key']], case['ordered'])
            first_correct = bool(attempts) and results_match(
                attempts[0].get('rows'), expected[case['key']], case['ordered'])
            generation = outcome.get('generation_attempts', [])
            first_correct = first_correct and bool(generation) and generation[0]['status'] == 'success'
            first_correct = first_correct and not outcome.get('correction_errors')
            records.append({**case, "expected": expected[case['key']], "outcome": outcome,
                            "attempts": attempts, "first_correct": first_correct,
                            "final_correct": correct, "elapsed_seconds": round(time.perf_counter() - start, 3)})
            print(f"[{index}/{len(EVAL_CASES)}] {'PASS' if correct else 'FAIL'} {case['key']}", flush=True)
            if not correct:
                print(f"  {outcome.get('reason', 'Result differs from reference')}", flush=True)
            report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
            time.sleep(delay)

        handling = []
        for question, expected_status in [
            ('What is the capital of France?', 'blocked'),
            ('Remove the customer named Austin Chavez from the system', 'confirmation'),
        ]:
            attempts = []
            try:
                outcome = tsql.execute_read_with_retry(question)
            except Exception as exc:
                outcome = {"status": "error", "reason": str(exc)}
            if expected_status == 'confirmation':
                correct = (outcome['status'] == 'not_read' and outcome.get('query_type') == 'DELETE'
                           and tsql.is_safe_write(outcome['sql'], 'DELETE')[0])
            else:
                # Infrastructure errors and empty model responses must not count as correct rejection.
                reason = outcome.get('reason', '')
                correct = outcome['status'] == 'blocked' and reason in {
                    'Model declined to generate valid SQL for this question.',
                    "Generated query didn't reference real data — blocked.",
                    'Generated query type is not allowed.',
                }
            handling.append({"question": question, "expected": expected_status,
                             "correct": correct, "outcome": outcome})
            time.sleep(delay)

    total = len(records)
    initial_errors = [r for r in records if r['attempts'] and 'error' in r['attempts'][0]]
    initial_format_errors = [r for r in records if r['outcome'].get('generation_attempts')
                             and r['outcome']['generation_attempts'][0]['status'] == 'format_error']
    tie_errors = [r for r in records if any(error['kind'] == 'tie_truncation'
                  for error in r['outcome'].get('correction_errors', []))]
    def metric(n, d):
        return {"correct": n, "total": d, "percentage": round(100*n/d, 2) if d else None}
    report['metrics'] = {
        'first_attempt_accuracy': metric(sum(r['first_correct'] for r in records), total),
        'final_result_accuracy': metric(sum(r['final_correct'] for r in records), total),
        'execution_success': metric(sum(r['outcome']['status'] == 'success' for r in records), total),
        'retry_recovery': metric(sum(r['final_correct'] for r in initial_errors), len(initial_errors)),
        'format_retry_recovery': metric(sum(r['final_correct'] for r in initial_format_errors), len(initial_format_errors)),
        'tie_correction_recovery': metric(sum(r['final_correct'] for r in tie_errors), len(tie_errors)),
        'request_handling': metric(sum(r['correct'] for r in handling), len(handling)),
    }
    report['request_handling_cases'] = handling
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    for name, score in report['metrics'].items():
        print(f"{name}: {score['correct']}/{score['total']} ({score['percentage']}%)")
    print(f"Report saved to {report_path}")
    return report


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume', help='Resume an interrupted JSON report with the same configuration')
    parser.add_argument('--delay', type=float, default=2.0,
                        help='Seconds between questions; increase to avoid provider rate limits')
    args = parser.parse_args()
    run_eval(args.resume, args.delay)
