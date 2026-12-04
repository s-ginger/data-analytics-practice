SELECT category, SUM(price * quantity) AS revenue
FROM sales_large
WHERE status = 'paid' AND date >= '2025-07-01'
GROUP BY category
ORDER BY revenue DESC;

SELECT category, SUM(price * quantity) AS revenue
FROM sales_large
WHERE status = 'paid' AND date >= '2025-03-01' AND date < '2025-03-08'
GROUP BY category
ORDER BY revenue DESC;

CREATE INDEX idx_sales_status_date ON sales_large(status, date);
