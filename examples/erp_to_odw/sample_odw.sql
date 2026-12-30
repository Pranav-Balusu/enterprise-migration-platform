CREATE SCHEMA odw;
CREATE TABLE odw.dim_customer (
    customer_id integer PRIMARY KEY,
    email_address text NOT NULL,
    created_at timestamptz NOT NULL
);
CREATE TABLE odw.fact_order (
    order_id integer PRIMARY KEY,
    customer_id integer NOT NULL REFERENCES odw.dim_customer (customer_id),
    order_total numeric(12, 2) NOT NULL
);
