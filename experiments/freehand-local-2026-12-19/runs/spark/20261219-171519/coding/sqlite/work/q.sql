SELECT name, SUM(amount) AS revenue
FROM customers c
JOIN orders o ON c.id = o.customer_id
GROUP BY c.id
ORDER BY revenue DESC
LIMIT 3;
