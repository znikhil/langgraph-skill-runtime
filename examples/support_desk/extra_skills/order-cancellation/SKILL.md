---
name: order-cancellation
description: Cancel an order before it ships. Use when a customer wants to cancel an order they no longer want.
metadata:
  include_tools:
    - find_order
    - cancel_order
---

# Order Cancellation

## Workflow

1. Call `find_order` to check the order status.
2. Only orders in `processing` status can be cancelled free of charge.
3. Ask the customer for a brief cancellation reason before calling `cancel_order`.
4. Confirm cancellation and mention that any prepaid amount reverses in 3-5 business days.

## Rules

- Never cancel an order that is `shipped` or `delivered`; direct the customer to returns instead.
- Never promise instant bank reversal for card payments.
