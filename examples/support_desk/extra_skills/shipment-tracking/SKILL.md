---
name: shipment-tracking
description: Fetch live courier tracking updates for shipped orders. Use when a customer asks for courier location, tracking link, or delivery delay.
metadata:
  include_tools:
    - find_order
    - track_shipment
---

# Shipment Tracking

## Workflow

1. Call `find_order` to confirm the order is `shipped`.
2. Call `track_shipment` to retrieve the latest courier scan.
3. If no tracking update has appeared for 48+ hours, apologize and advise waiting 24 hours before raising a missing-package ticket.

## Rules

- Do not call `track_shipment` for `processing` or `delivered` orders.
- Only share city-level hub locations from the courier feed.
