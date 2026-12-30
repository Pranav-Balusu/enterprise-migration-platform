INSERT INTO public.customers (customer_id, email) VALUES
    (1, 'a@example.com'), (2, 'b@example.com');
INSERT INTO public.orders (order_id, customer_id, total) VALUES
    (10, 1, 99.50), (11, 1, 20.00), (12, 2, 500.25);
