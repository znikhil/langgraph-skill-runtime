---
name: shipping-changes
description: Change the delivery address of an order that has not shipped yet. Use when a customer wants to update where an order is delivered.
metadata:
  include_tools:
    - find_order
    - change_delivery_address
---

# Shipping Changes

## Workflow

1. Call `find_order`. Addresses can only change while the status is `processing`.
2. Repeat the new address back to the customer and wait for them to confirm it.
3. Only after confirmation, call `change_delivery_address`.

## Rules

- If the order has shipped, explain that the address can no longer be changed and
  suggest contacting the courier with the tracking number.
- Never change an address without explicit confirmation in this conversation.
