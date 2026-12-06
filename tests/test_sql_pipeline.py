import os
import unittest
import sqlite3
from contextlib import closing
from unittest.mock import patch


class SQLPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Construct clients without using credentials or making external calls.
        with patch.dict(os.environ, {'GROQ_API_KEY': 'test-key'}):
            import core.text_to_sql as tsql
        cls.tsql = tsql

    def test_recovered_format_error_is_visible_in_outcome(self):
        import json
        tsql = self.tsql
        with patch.object(type(tsql.sql_chain), 'invoke', side_effect=[
            json.JSONDecodeError('invalid', '', 0),
            tsql.SQLGenerationResult(sql='SELECT COUNT(*) FROM customers'),
        ]), patch.object(tsql, 'run_query_with_columns', return_value=(['count'], [(50,)])), \
                patch('core.structured_output.time.sleep'):
            outcome = tsql.execute_read_with_retry('How many customers?')
        self.assertEqual(outcome['status'], 'success')
        self.assertEqual(outcome['attempts'], 1)
        self.assertEqual([a['status'] for a in outcome['generation_attempts']], ['format_error', 'success'])

    def test_generated_write_never_executed_as_read(self):
        tsql = self.tsql
        with patch.object(type(tsql.sql_chain), 'invoke', return_value=tsql.SQLGenerationResult(
                sql='DELETE FROM customers WHERE customer_id = 1')), \
                patch.object(tsql, 'run_query_with_columns') as execute:
            outcome = tsql.execute_read_with_retry('Remove customer 1')
        self.assertEqual(outcome['status'], 'not_read')
        execute.assert_not_called()

    def test_multiple_statements_and_structural_sql_remain_blocked(self):
        tsql = self.tsql
        for sql in ['SELECT * FROM customers; DELETE FROM customers;', 'DROP TABLE customers;']:
            with self.subTest(sql=sql), patch.object(type(tsql.sql_chain), 'invoke',
                    return_value=tsql.SQLGenerationResult(sql=sql)), \
                    patch.object(tsql, 'run_query_with_columns') as execute:
                self.assertEqual(tsql.execute_read_with_retry('question')['status'], 'blocked')
                execute.assert_not_called()

    def test_explicit_refusal_is_not_a_missing_response(self):
        tsql = self.tsql
        with patch.object(type(tsql.sql_chain), 'invoke', return_value=tsql.SQLGenerationResult(sql='')):
            outcome = tsql.execute_read_with_retry('Unrelated question')
        self.assertEqual(outcome['reason'], 'Model declined to generate valid SQL for this question.')

    def test_tied_library_results_are_corrected_before_execution(self):
        tsql = self.tsql
        bad = ('SELECT b.title FROM books b JOIN loans l USING(book_id) '
               'GROUP BY b.book_id ORDER BY COUNT(*) DESC LIMIT 1')
        good = '''WITH counts AS (
            SELECT b.title, COUNT(*) AS n FROM books b JOIN loans l USING(book_id)
            GROUP BY b.book_id
        ), ranked AS (
            SELECT title, RANK() OVER (ORDER BY n DESC) AS position FROM counts
        ) SELECT title FROM ranked WHERE position = 1'''
        db = tsql.SQLDatabase.from_uri('sqlite:///data/library_demo.db')

        def read(sql):
            with closing(sqlite3.connect('file:data/library_demo.db?mode=ro', uri=True)) as conn:
                cursor = conn.execute(sql)
                return [d[0] for d in cursor.description], cursor.fetchall()

        try:
            with patch.object(tsql, 'db', db), patch.object(type(tsql.sql_chain), 'invoke',
                    side_effect=[tsql.SQLGenerationResult(sql=bad), tsql.SQLGenerationResult(sql=good)]) as model, \
                    patch.object(tsql, 'run_query_with_columns', side_effect=read) as execute:
                outcome = tsql.execute_read_with_retry('Which books were borrowed the most?')
            self.assertEqual(outcome['status'], 'success')
            self.assertEqual(set(outcome['rows']), {('Python Foundations',), ('SQL Made Simple',)})
            self.assertEqual(outcome['attempts'], 2)
            self.assertEqual(outcome['correction_errors'][0]['kind'], 'tie_truncation')
            self.assertIn('Return all ties', model.call_args.args[0]['question'])
            execute.assert_called_once()
            self.assertNotIn('LIMIT 1', execute.call_args.args[0])
        finally:
            db._engine.dispose()

    def test_persistent_tie_error_stops_at_retry_limit(self):
        tsql = self.tsql
        with patch.object(type(tsql.sql_chain), 'invoke', return_value=tsql.SQLGenerationResult(
                sql='SELECT name FROM customers ORDER BY customer_id DESC LIMIT 1')) as model, \
                patch.object(tsql, 'run_query_with_columns') as execute:
            outcome = tsql.execute_read_with_retry('Which customer has the highest customer_id?')
        self.assertEqual(outcome['status'], 'failed')
        self.assertEqual(model.call_count, 3)
        execute.assert_not_called()

    def test_explicit_counts_and_nested_limits_remain_allowed(self):
        for question in ['Show the top 3 books', 'Show the top three books',
                         'Return just one most borrowed book', 'Which book was borrowed most? Limit to 1',
                         'Show the first book', 'Show books from 2026']:
            with self.subTest(question=question):
                self.assertIsNone(self.tsql.tie_truncation_reason(question, 'SELECT title FROM books LIMIT 1'))
        self.assertIsNone(self.tsql.tie_truncation_reason(
            'Which books are the most expensive?',
            'SELECT title FROM books WHERE price = (SELECT price FROM books ORDER BY price DESC LIMIT 1)'))

    def test_unrelated_number_does_not_authorize_truncation(self):
        self.assertIsNotNone(self.tsql.tie_truncation_reason(
            'Which books published in 2026 were borrowed the most?',
            'SELECT title FROM books LIMIT 1'))


if __name__ == '__main__':
    unittest.main()
