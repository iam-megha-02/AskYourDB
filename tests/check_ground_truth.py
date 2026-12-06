import sqlite3


GROUND_TRUTH_SQL = {
    "customer_count": "SELECT COUNT(*) FROM customers",
    "product_count": "SELECT COUNT(*) FROM products",
    "order_count": "SELECT COUNT(*) FROM orders",
    "customers_never_ordered": """
        SELECT c.name FROM customers c
        LEFT JOIN orders o ON c.customer_id = o.customer_id
        WHERE o.order_id IS NULL
    """,
    "products_never_ordered": """
        SELECT p.name FROM products p
        LEFT JOIN order_items oi ON p.product_id = oi.product_id
        WHERE oi.order_item_id IS NULL
    """,
    "best_selling_category": """
        WITH category_revenue AS (
            SELECT p.category, SUM(oi.quantity * oi.unit_price) AS revenue
            FROM order_items oi
            JOIN products p ON oi.product_id = p.product_id
            GROUP BY p.category
        ), ranked AS (
            SELECT category, RANK() OVER (ORDER BY revenue DESC) AS rank
            FROM category_revenue
        )
        SELECT category FROM ranked WHERE rank = 1
    """,
    "cancelled_order_percentage": """
        SELECT ROUND(100.0 * SUM(CASE WHEN status = 'cancelled' THEN 1 ELSE 0 END) / COUNT(*), 2)
        FROM orders
    """,
    "top_ordering_customers": """
        WITH order_counts AS (
            SELECT customer_id, COUNT(*) AS order_count
            FROM orders
            GROUP BY customer_id
        ), ranked AS (
            SELECT customer_id, RANK() OVER (ORDER BY order_count DESC) AS rank
            FROM order_counts
        )
        SELECT c.name
        FROM ranked r
        JOIN customers c ON c.customer_id = r.customer_id
        WHERE r.rank = 1
    """,
    "customers_above_average_spend": """
        WITH spend AS (
            SELECT o.customer_id, SUM(oi.quantity * oi.unit_price) AS total
            FROM orders o
            JOIN order_items oi ON o.order_id = oi.order_id
            GROUP BY o.customer_id
        )
        SELECT COUNT(*) FROM spend WHERE total > (SELECT AVG(total) FROM spend)
    """,
    "customers_with_more_than_three_categories": """
        SELECT COUNT(*) FROM (
            SELECT c.customer_id
            FROM customers c
            JOIN orders o ON c.customer_id = o.customer_id
            JOIN order_items oi ON o.order_id = oi.order_id
            JOIN products p ON oi.product_id = p.product_id
            GROUP BY c.customer_id
            HAVING COUNT(DISTINCT p.category) > 3
        )
    """,
    "top_ten_customer_revenue_percentage": """
        WITH spend AS (
            SELECT o.customer_id, SUM(oi.quantity * oi.unit_price) AS total
            FROM orders o
            JOIN order_items oi ON o.order_id = oi.order_id
            GROUP BY o.customer_id
        ), ranked AS (
            SELECT total, ROW_NUMBER() OVER (ORDER BY total DESC, customer_id ASC) AS rank FROM spend
        )
        SELECT ROUND(100.0 * (SELECT SUM(total) FROM ranked WHERE rank <= 10) /
                     (SELECT SUM(total) FROM spend), 2)
    """,
    "months_with_orders": "SELECT COUNT(DISTINCT strftime('%Y-%m', order_date)) FROM orders",
    "customers_never_ordered_electronics": """
        SELECT c.name FROM customers c
        WHERE c.customer_id NOT IN (
            SELECT o.customer_id
            FROM orders o
            JOIN order_items oi ON o.order_id = oi.order_id
            JOIN products p ON oi.product_id = p.product_id
            WHERE p.category = 'Electronics'
        )
    """,
}

GROUND_TRUTH_SQL.update({
    "top_three_by_city": """
        WITH spend AS (
            SELECT c.city, c.customer_id, SUM(oi.quantity * oi.unit_price) AS total_spend
            FROM customers c JOIN orders o USING(customer_id)
            JOIN order_items oi USING(order_id) GROUP BY c.customer_id, c.city
        ), ranked AS (
            SELECT *, ROW_NUMBER() OVER (
                PARTITION BY city ORDER BY total_spend DESC, customer_id ASC
            ) AS position FROM spend
        ) SELECT city, customer_id, total_spend FROM ranked WHERE position <= 3
    """,
    "monthly_change": """
        WITH monthly AS (
            SELECT strftime('%Y-%m', order_date) AS month, COUNT(*) AS n
            FROM orders GROUP BY month
        ) SELECT month, n, ABS(n - LAG(n) OVER (ORDER BY month)) FROM monthly ORDER BY month
    """,
    "above_average_orders": """
        WITH totals AS (
            SELECT o.order_id, o.customer_id, SUM(oi.quantity * oi.unit_price) AS total
            FROM orders o JOIN order_items oi USING(order_id) GROUP BY o.order_id, o.customer_id
        ) SELECT order_id FROM totals t WHERE total > (
            SELECT AVG(total) FROM totals other WHERE other.customer_id = t.customer_id
        )
    """,
    "product_ranks": """
        WITH revenue AS (
            SELECT product_id, SUM(quantity * unit_price) AS revenue
            FROM order_items GROUP BY product_id
        ), ranked AS (
            SELECT product_id, revenue, RANK() OVER (ORDER BY revenue DESC) AS position
            FROM revenue
        ) SELECT product_id, revenue, position FROM ranked WHERE position BETWEEN 10 AND 15
    """,
})


GROUND_TRUTH_SQL.update({
    'orders_by_status': 'SELECT status, COUNT(*) FROM orders GROUP BY status',
    'completed_revenue': """
        SELECT ROUND(SUM(oi.quantity * oi.unit_price), 2)
        FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
        WHERE o.status = 'completed'
    """,
    'january_2026_orders': """
        SELECT COUNT(*) FROM orders
        WHERE order_date >= '2026-01-01' AND order_date < '2026-02-01'
    """,
    'cheapest_products': 'SELECT name FROM products WHERE price = (SELECT MIN(price) FROM products)',
    'average_completed_order': """
        SELECT ROUND(AVG(total), 2) FROM (
            SELECT o.order_id, SUM(oi.quantity * oi.unit_price) AS total
            FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
            WHERE o.status = 'completed' GROUP BY o.order_id
        )
    """,
    'customers_without_completed_orders': """
        SELECT c.customer_id FROM customers c WHERE NOT EXISTS (
            SELECT 1 FROM orders o WHERE o.customer_id = c.customer_id AND o.status = 'completed'
        )
    """,
    'units_by_category': """
        SELECT p.category, SUM(oi.quantity)
        FROM products p JOIN order_items oi ON oi.product_id = p.product_id
        GROUP BY p.category
    """,
})


GROUND_TRUTH_SQL.update({
    'running_completed_revenue': """
        WITH monthly AS (
            SELECT strftime('%Y-%m', o.order_date) AS month,
                   SUM(oi.quantity * oi.unit_price) AS revenue
            FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
            WHERE o.status = 'completed' GROUP BY month
        ) SELECT month, ROUND(revenue, 2),
                 ROUND(SUM(revenue) OVER (ORDER BY month ROWS UNBOUNDED PRECEDING), 2)
          FROM monthly ORDER BY month
    """,
    'category_top_two_revenue_share': """
        WITH revenue AS (
            SELECT p.category, p.product_id, SUM(oi.quantity * oi.unit_price) AS amount
            FROM products p JOIN order_items oi ON oi.product_id = p.product_id
            GROUP BY p.category, p.product_id
        ), ranked AS (
            SELECT *, DENSE_RANK() OVER (PARTITION BY category ORDER BY amount DESC) AS position,
                   SUM(amount) OVER (PARTITION BY category) AS category_total
            FROM revenue
        ) SELECT category, product_id, ROUND(amount, 2), ROUND(100.0 * amount / category_total, 2)
          FROM ranked WHERE position <= 2
    """,
    'repeat_product_buyers': """
        SELECT o.customer_id, oi.product_id, COUNT(DISTINCT o.order_id)
        FROM orders o JOIN order_items oi ON oi.order_id = o.order_id
        WHERE o.status = 'completed' GROUP BY o.customer_id, oi.product_id
        HAVING COUNT(DISTINCT o.order_id) >= 2
    """,
    'consecutive_month_customers': """
        WITH months AS (
            SELECT DISTINCT customer_id,
                   CAST(strftime('%Y', order_date) AS INTEGER) * 12
                   + CAST(strftime('%m', order_date) AS INTEGER) AS month_number
            FROM orders
        ) SELECT DISTINCT a.customer_id FROM months a JOIN months b
          ON a.customer_id = b.customer_id AND b.month_number = a.month_number + 1
    """,
    'second_order_within_thirty_days': """
        WITH ordered AS (
            SELECT customer_id, order_id, order_date,
                   ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY order_date, order_id) AS position,
                   LAG(order_date) OVER (PARTITION BY customer_id ORDER BY order_date, order_id) AS previous_date
            FROM orders
        ) SELECT customer_id, order_id, CAST(julianday(order_date) - julianday(previous_date) AS INTEGER)
          FROM ordered WHERE position = 2
          AND julianday(order_date) - julianday(previous_date) BETWEEN 0 AND 30
    """,
})


def get_ground_truth(db_path="data/ecommerce.db"):
    conn = sqlite3.connect(db_path)
    try:
        return {
            name: conn.execute(sql).fetchall()
            for name, sql in GROUND_TRUTH_SQL.items()
        }
    finally:
        conn.close()


if __name__ == "__main__":
    for name, rows in get_ground_truth().items():
        print(f"--- {name} ---")
        print(rows)
