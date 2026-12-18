-- Selection + projection
SELECT DISTINCT category FROM ratings WHERE user_id=1;

-- Rename + equijoin
SELECT u.username,s.color FROM users AS u JOIN account_seats AS s ON u.user_id=s.user_id;

-- Union
SELECT model_id FROM played_models UNION SELECT model_id FROM analyzing_models;

-- Intersection
SELECT model_id FROM played_models INTERSECT SELECT model_id FROM analyzing_models;

-- Difference
SELECT user_id FROM ratings WHERE category='Rapid' EXCEPT SELECT user_id FROM ratings WHERE category='Blitz';

-- Cartesian product
SELECT model_id,time_control_id FROM ai_models CROSS JOIN time_controls;

-- Theta join
SELECT a.user_id,b.user_id FROM ratings a JOIN ratings b ON a.category=b.category AND a.rating>b.rating AND a.user_id<>b.user_id;

-- Natural join
SELECT * FROM (SELECT user_id,username FROM users) AS u NATURAL JOIN (SELECT user_id,category,rating FROM ratings) AS r;

-- Left outer join
SELECT u.username,r.rating FROM users u LEFT JOIN ratings r ON r.user_id=u.user_id;

-- Right outer join
SELECT u.username,r.rating FROM ratings r RIGHT JOIN users u ON r.user_id=u.user_id;

-- Full outer join
WITH a AS (SELECT user_id,rating FROM ratings WHERE category='Rapid'), b AS (SELECT user_id,rating FROM ratings WHERE category='Blitz') SELECT coalesce(a.user_id,b.user_id),a.rating,b.rating FROM a LEFT JOIN b ON a.user_id=b.user_id UNION ALL SELECT b.user_id,NULL,b.rating FROM b LEFT JOIN a ON a.user_id=b.user_id WHERE a.user_id IS NULL;

-- Division
SELECT u.user_id FROM users u WHERE NOT EXISTS (SELECT 1 FROM puzzles p WHERE NOT EXISTS (SELECT 1 FROM puzzle_attempts a WHERE a.user_id=u.user_id AND a.puzzle_id=p.puzzle_id AND a.outcome='solved'));

-- Grouping and aggregation
SELECT category,count(*),min(rating),max(rating),avg(rating),sum(rating) FROM ratings GROUP BY category;