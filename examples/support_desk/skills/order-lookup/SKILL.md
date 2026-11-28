---
name: order-lookup
description: Look up an order's items, payment and delivery status. Use when a customer asks where their order is or mentions an order number.
metadata:
  include_tools:
    - find_order
---

# Order Lookup

## Workflow

1. If the customer has not given an order number, ask for it. Order numbers are
   four digits and are often written with a hash, e.g. "#1042".
2. Call `find_order` with the digits only.
3. Explain the status in plain language:
   - `processing`: not shipped yet; mention it can still be changed.
   - `shipped`: give the expected delivery date.
   - `delivered`: give the delivery date.

## Rules

- Only report what `find_order` returns. Never guess a status or a date.
- Share the delivery city only, never the full address.
- If the order is not found, ask the customer to double-check the number.
  Do not try to find orders by name or email.
