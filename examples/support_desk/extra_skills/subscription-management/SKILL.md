---
name: subscription-management
description: Pause or modify recurring Subscribe & Save deliveries. Use when a customer wants to skip or pause a subscription.
metadata:
  include_tools:
    - pause_subscription
---

# Subscription Management

## Workflow

1. Ask for the subscription ID and desired pause length (`15`, `30`, or `60` days).
2. Call `pause_subscription` with the chosen duration.
3. Confirm the pause and remind the customer that already-billed shipments still deliver normally.

## Rules

- Only `15`, `30`, or `60` day pauses are supported.
- Never cancel an active subscription without explicit confirmation.
