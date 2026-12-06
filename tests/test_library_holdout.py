import sqlite3
import unittest
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date
from tests.library_holdout import CASES
from tests.eval_library_holdout import answer_projection
from tests.eval_set import results_match


class LibraryHoldoutTests(unittest.TestCase):
    def test_projection_allows_extra_columns_and_reordering(self):
        self.assertIsNotNone(answer_projection([(1, 3, 'Mira'), (2, 4, 'Arjun')], [('Mira', 3), ('Arjun', 4)]))

    def test_projection_cannot_hide_wrong_or_duplicate_rows(self):
        self.assertIsNone(answer_projection([('Mira',3),('Arjun',4)], [('Mira',4),('Arjun',3)]))
        self.assertIsNone(answer_projection([('Mira',3),('Mira',3)], [('Mira',3)]))
        self.assertIsNone(answer_projection([('Mira',3),('Mira',3)], [('Mira',3),('Arjun',3)]))

    def test_missing_output_is_not_an_empty_answer(self):
        self.assertIsNone(answer_projection(None, []))
        self.assertEqual(answer_projection([], []), [])

    def test_references_match_independent_python_calculations(self):
        with closing(sqlite3.connect('file:data/library_demo.db?mode=ro',uri=True)) as conn:
            conn.row_factory=sqlite3.Row
            authors={r['author_id']:dict(r) for r in conn.execute('SELECT * FROM authors')}
            books={r['book_id']:dict(r) for r in conn.execute('SELECT * FROM books')}
            members={r['member_id']:dict(r) for r in conn.execute('SELECT * FROM members')}
            loans=[dict(r) for r in conn.execute('SELECT * FROM loans')]
            reference={key:[tuple(r) for r in conn.execute(sql)] for key,_,sql in CASES}
        borrowed={l['book_id'] for l in loans}
        books_per_author=Counter(b['author_id'] for b in books.values())
        loans_per_genre=Counter(books[l['book_id']]['genre'] for l in loans)
        activity=Counter(l['member_id'] for l in loans)
        genres_by_member=defaultdict(set)
        for loan in loans:
            genres_by_member[loan['member_id']].add(books[loan['book_id']]['genre'])
        def titles(ids):
            return [(books[i]['title'],) for i in set(ids)]
        def names(ids):
            return [(members[i]['name'],) for i in set(ids)]
        expected={
            'science_books': titles(i for i,b in books.items() if b['genre']=='Science'),
            'books_per_author': [(a['name'],books_per_author[i]) for i,a in authors.items()],
            'members_per_city': list(Counter(m['city'] for m in members.values()).items()),
            'early_members': [(sum(m['joined_date']<'2026-03-01' for m in members.values()),)],
            'older_books': titles(i for i,b in books.items() if b['published_year']<2022),
            'loans_per_genre': [(genre,loans_per_genre[genre]) for genre in {b['genre'] for b in books.values()}],
            'sql_borrowers': names(l['member_id'] for l in loans if books[l['book_id']]['title']=='SQL Made Simple'),
            'asha_books': titles(l['book_id'] for l in loans if members[l['member_id']]['name']=='Asha Patel'),
            'overdue_books': titles(l['book_id'] for l in loans if l['returned_date'] is None and l['due_date']<'2026-12-06'),
            'late_returns': titles(l['book_id'] for l in loans if l['returned_date'] and l['returned_date']>l['due_date']),
            'current_borrowers': names(l['member_id'] for l in loans if l['returned_date'] is None),
            'authors_unborrowed': [(authors[i]['name'],) for i in {b['author_id'] for k,b in books.items() if k not in borrowed}],
            'most_active_members': names(i for i,n in activity.items() if n==max(activity.values())),
            'varied_readers': names(i for i,g in genres_by_member.items() if len(g)>=2),
            'october_loans': [(sum(l['borrowed_date'].startswith('2026-10') for l in loans),)],
            'fiction_and_technology': names(i for i,g in genres_by_member.items() if {'Fiction','Technology'}<=g),
            'loans_per_city': [(city,sum(members[l['member_id']]['city']==city for l in loans)) for city in {m['city'] for m in members.values()}],
        }
        returned_days=[(date.fromisoformat(l['returned_date'])-date.fromisoformat(l['borrowed_date'])).days for l in loans if l['returned_date']]
        expected['average_return_days']=[(sum(returned_days)/len(returned_days),)]
        september={l['book_id'] for l in loans if l['borrowed_date'].startswith('2026-09')}
        october={l['book_id'] for l in loans if l['borrowed_date'].startswith('2026-10')}
        expected['both_months']=titles(september & october)
        expected['unborrowed_per_genre']=[(genre,sum(b['genre']==genre and i not in borrowed for i,b in books.items())) for genre in {b['genre'] for b in books.values()}]
        self.assertEqual(len(CASES),20)
        self.assertEqual(set(reference),set(expected))
        for key,rows in expected.items():
            with self.subTest(question=key):
                self.assertTrue(results_match(reference[key],rows), (reference[key],rows))


if __name__=='__main__':
    unittest.main()
