"""Create a small, reproducible library database for testing database uploads."""
from pathlib import Path
import sqlite3

TARGET = Path(__file__).resolve().parents[1] / 'data' / 'library_demo.db'


def main():
    if TARGET.exists():
        raise SystemExit(f'File already exists; refusing to overwrite: {TARGET}')
    TARGET.parent.mkdir(exist_ok=True)
    with sqlite3.connect(TARGET) as conn:
        conn.execute('PRAGMA foreign_keys = ON')
        conn.executescript('''
            CREATE TABLE authors (
                author_id INTEGER PRIMARY KEY,
                name TEXT NOT NULL
            );
            CREATE TABLE books (
                book_id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                author_id INTEGER NOT NULL REFERENCES authors(author_id),
                genre TEXT NOT NULL,
                published_year INTEGER NOT NULL
            );
            CREATE TABLE members (
                member_id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                city TEXT NOT NULL,
                joined_date TEXT NOT NULL
            );
            CREATE TABLE loans (
                loan_id INTEGER PRIMARY KEY,
                book_id INTEGER NOT NULL REFERENCES books(book_id),
                member_id INTEGER NOT NULL REFERENCES members(member_id),
                borrowed_date TEXT NOT NULL,
                due_date TEXT NOT NULL,
                returned_date TEXT,
                CHECK (due_date >= borrowed_date),
                CHECK (returned_date IS NULL OR returned_date >= borrowed_date)
            );
        ''')
        conn.executemany('INSERT INTO authors VALUES (?, ?)', [
            (1, 'Mira Sen'), (2, 'Arjun Rao'), (3, 'Leena Shah'), (4, 'Dev Kapoor')])
        conn.executemany('INSERT INTO books VALUES (?, ?, ?, ?, ?)', [
            (1, 'Python Foundations', 1, 'Technology', 2023),
            (2, 'SQL Made Simple', 1, 'Technology', 2024),
            (3, 'The Mumbai Mystery', 2, 'Fiction', 2021),
            (4, 'Gardens of Tomorrow', 3, 'Science', 2022),
            (5, 'A Short History of Maps', 4, 'History', 2020),
            (6, 'Learning the Night Sky', 3, 'Science', 2023),
            (7, 'The Last Train', 2, 'Fiction', 2024),
            (8, 'Designing Useful Apps', 1, 'Technology', 2025),
            (9, 'Rivers and Civilizations', 4, 'History', 2022),
            (10, 'Small Worlds', 3, 'Science', 2025),
            (11, 'Letters from Pune', 2, 'Fiction', 2025),
            (12, 'The Forgotten Atlas', 4, 'History', 2019)])
        conn.executemany('INSERT INTO members VALUES (?, ?, ?, ?)', [
            (1, 'Asha Patel', 'Mumbai', '2026-01-05'),
            (2, 'Ravi Kumar', 'Mumbai', '2026-01-12'),
            (3, 'Meera Shah', 'Pune', '2026-02-02'),
            (4, 'Kabir Khan', 'Pune', '2026-02-15'),
            (5, 'Nisha Rao', 'Delhi', '2026-03-01'),
            (6, 'Arun Das', 'Delhi', '2026-03-20'),
            (7, 'Sara Ali', 'Mumbai', '2026-04-11'),
            (8, 'Vikram Jain', 'Pune', '2026-05-09'),
            (9, 'Ananya Bose', 'Delhi', '2026-06-18'),
            (10, 'Rohan Mehta', 'Mumbai', '2026-07-02')])
        conn.executemany('INSERT INTO loans VALUES (?, ?, ?, ?, ?, ?)', [
            (1,1,1,'2026-09-01','2026-09-15','2026-09-12'),
            (2,2,2,'2026-09-02','2026-09-16','2026-09-14'),
            (3,3,3,'2026-09-05','2026-09-19','2026-09-20'),
            (4,4,4,'2026-09-08','2026-09-22','2026-09-21'),
            (5,5,5,'2026-09-10','2026-09-24','2026-09-23'),
            (6,1,2,'2026-10-01','2026-10-15','2026-10-10'),
            (7,2,1,'2026-10-03','2026-10-17','2026-10-15'),
            (8,6,6,'2026-10-06','2026-10-20','2026-10-18'),
            (9,7,7,'2026-10-08','2026-10-22','2026-10-21'),
            (10,8,8,'2026-10-10','2026-10-24','2026-10-24'),
            (11,1,3,'2026-11-01','2026-11-15','2026-11-12'),
            (12,2,4,'2026-11-03','2026-11-17','2026-11-16'),
            (13,9,5,'2026-11-08','2026-11-22','2026-11-20'),
            (14,10,6,'2026-11-12','2026-11-26','2026-11-24'),
            (15,3,1,'2026-11-15','2026-11-29',None),
            (16,4,2,'2026-11-20','2026-12-04',None),
            (17,5,7,'2026-11-28','2026-12-12',None),
            (18,6,8,'2026-12-01','2026-12-15',None)])
        assert conn.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert conn.execute('PRAGMA foreign_key_check').fetchall() == []
        for table in ('authors', 'books', 'members', 'loans'):
            print(table, conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0])
    print(f'Created {TARGET} ({TARGET.stat().st_size:,} bytes)')


if __name__ == '__main__':
    main()
