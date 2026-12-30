CREATE TABLE IF NOT EXISTS products (
    id    SERIAL PRIMARY KEY,
    name  TEXT NOT NULL,
    price NUMERIC(10, 2) NOT NULL,
    stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0)
);

CREATE TABLE IF NOT EXISTS orders (
    id         SERIAL PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES products(id),
    qty        INTEGER NOT NULL CHECK (qty > 0 AND qty <= 1000),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO products (name, price, stock) VALUES
    ('Mechanical Keyboard', 89.00, 25),
    ('Wireless Mouse',      39.50, 60),
    ('27" Monitor',        229.00, 12),
    ('USB-C Hub',           49.99, 40),
    ('Laptop Stand',        34.00, 30)
ON CONFLICT DO NOTHING;
