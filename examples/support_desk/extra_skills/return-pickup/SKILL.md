---
name: return-pickup
description: Schedule a courier pickup for a change-of-mind return within 30 days. Use when a customer wants to return an undamaged item.
metadata:
  include_tools:
    - find_order
    - schedule_return_pickup
---

# Return Pickup

## Workflow

1. Call `find_order` to confirm the order is `delivered` and within 30 days.
2. Ask the customer for their preferred pickup date and slot (`morning` or `evening`).
3. Call `schedule_return_pickup` once the customer confirms the slot.
4. Remind them to keep original tags and packaging intact for courier inspection.

## Rules

- Change-of-mind returns do not receive instant refunds; refund is issued after warehouse quality check.
- Never schedule a pickup for an order that has not been delivered yet.
