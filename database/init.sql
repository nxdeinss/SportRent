CREATE TABLE IF NOT EXISTS equipment (
    id SERIAL PRIMARY KEY,
    name VARCHAR(150) NOT NULL,
    price INTEGER NOT NULL CHECK (price > 0),
    available BOOLEAN NOT NULL DEFAULT TRUE
);

INSERT INTO equipment (name, price, available)
VALUES
    ('Горный велосипед', 800, TRUE),
    ('Сноуборд', 1200, TRUE),
    ('Коньки', 400, TRUE),
    ('Теннисная ракетка', 300, TRUE),
    ('Самокат', 600, TRUE),
    ('Горные лыжи', 1000, TRUE);