CREATE TABLE customers (
    customer_id integer PRIMARY KEY,
    email varchar(200) NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE orders (
    order_id integer PRIMARY KEY,
    customer_id integer NOT NULL REFERENCES customers (customer_id),
    total numeric(12, 2) NOT NULL
);
CREATE INDEX ix_orders_customer ON orders (customer_id);
