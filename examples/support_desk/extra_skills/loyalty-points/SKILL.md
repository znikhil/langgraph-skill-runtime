---
name: loyalty-points
description: Check a customer's rewards balance, tier perks, and point redemption rules. Use for loyalty or rewards questions.
metadata:
  include_tools:
    - check_loyalty_points
---

# Loyalty Points

## Workflow

1. Ask for the customer's registered email address if not provided.
2. Call `check_loyalty_points` to fetch their current balance and tier.
3. Explain redemption value clearly: 100 points equals ₹25, redeemable in multiples of 100.

## Rules

- Points expire 12 months after they are earned.
- Points cannot be redeemed on gift cards or shipping fees.
