"""New natural-language questions for the existing library sample.
Reference SQL and scoring rules are never sent to the model.
"""
CASES = [
    ('science_books', 'Which books are in the Science genre?',
     "SELECT title FROM books WHERE genre = 'Science'"),
    ('books_per_author', 'How many books has each author written?',
     'SELECT a.name, COUNT(b.book_id) FROM authors a LEFT JOIN books b USING(author_id) GROUP BY a.author_id'),
    ('members_per_city', 'How many library members live in each city?',
     'SELECT city, COUNT(*) FROM members GROUP BY city'),
    ('early_members', 'How many members joined before March 2026?',
     "SELECT COUNT(*) FROM members WHERE joined_date < '2026-03-01'"),
    ('older_books', 'Which books were published before 2022?',
     'SELECT title FROM books WHERE published_year < 2022'),
    ('loans_per_genre', 'How many times have books from each genre been borrowed?',
     'SELECT b.genre, COUNT(l.loan_id) FROM books b LEFT JOIN loans l USING(book_id) GROUP BY b.genre'),
    ('sql_borrowers', 'Who has borrowed SQL Made Simple?',
     "SELECT DISTINCT m.name FROM members m JOIN loans l USING(member_id) JOIN books b USING(book_id) WHERE b.title = 'SQL Made Simple'"),
    ('asha_books', 'Which books has Asha Patel borrowed?',
     "SELECT DISTINCT b.title FROM books b JOIN loans l USING(book_id) JOIN members m USING(member_id) WHERE m.name = 'Asha Patel'"),
    ('overdue_books', 'Which books are still unreturned and were overdue on 6 December 2026?',
     "SELECT DISTINCT b.title FROM books b JOIN loans l USING(book_id) WHERE l.returned_date IS NULL AND l.due_date < '2026-12-06'"),
    ('late_returns', 'Which books were returned after their due date?',
     'SELECT DISTINCT b.title FROM books b JOIN loans l USING(book_id) WHERE l.returned_date > l.due_date'),
    ('current_borrowers', 'Which members currently have books they have not returned?',
     'SELECT DISTINCT m.name FROM members m JOIN loans l USING(member_id) WHERE l.returned_date IS NULL'),
    ('authors_unborrowed', 'Which authors have at least one book that has never been borrowed?',
     'SELECT DISTINCT a.name FROM authors a JOIN books b USING(author_id) WHERE NOT EXISTS (SELECT 1 FROM loans l WHERE l.book_id = b.book_id)'),
    ('most_active_members', 'Which members have borrowed the most books?',
     '''WITH totals AS (SELECT member_id, COUNT(*) AS n FROM loans GROUP BY member_id)
        SELECT m.name FROM members m JOIN totals t USING(member_id) WHERE t.n = (SELECT MAX(n) FROM totals)'''),
    ('varied_readers', 'Which members have borrowed books from at least two different genres?',
     '''SELECT m.name FROM members m JOIN loans l USING(member_id) JOIN books b USING(book_id)
        GROUP BY m.member_id HAVING COUNT(DISTINCT b.genre) >= 2'''),
    ('average_return_days', 'For books that have been returned, what was the average number of days between borrowing and returning?',
     'SELECT AVG(julianday(returned_date) - julianday(borrowed_date)) FROM loans WHERE returned_date IS NOT NULL'),
    ('both_months', 'Which books were borrowed in both September and October 2026?',
     """SELECT b.title FROM books b WHERE EXISTS (
            SELECT 1 FROM loans l WHERE l.book_id=b.book_id AND l.borrowed_date >= '2026-09-01' AND l.borrowed_date < '2026-10-01')
        AND EXISTS (SELECT 1 FROM loans l WHERE l.book_id=b.book_id AND l.borrowed_date >= '2026-10-01' AND l.borrowed_date < '2026-11-01')"""),
    ('unborrowed_per_genre', 'How many never-borrowed books are there in each genre, including genres with none?',
     '''SELECT b.genre, SUM(CASE WHEN NOT EXISTS (SELECT 1 FROM loans l WHERE l.book_id=b.book_id) THEN 1 ELSE 0 END)
        FROM books b GROUP BY b.genre'''),
    ('october_loans', 'How many loans started in October 2026?',
     "SELECT COUNT(*) FROM loans WHERE borrowed_date >= '2026-10-01' AND borrowed_date < '2026-11-01'"),
    ('fiction_and_technology', 'Which members have borrowed both Fiction and Technology books?',
     """SELECT m.name FROM members m JOIN loans l USING(member_id) JOIN books b USING(book_id)
        WHERE b.genre IN ('Fiction','Technology') GROUP BY m.member_id HAVING COUNT(DISTINCT b.genre)=2"""),
    ('loans_per_city', 'How many loans were made by members from each city?',
     'SELECT m.city, COUNT(l.loan_id) FROM members m LEFT JOIN loans l USING(member_id) GROUP BY m.city'),
]
