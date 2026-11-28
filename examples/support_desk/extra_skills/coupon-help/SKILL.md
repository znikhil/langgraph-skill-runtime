---
name: coupon-help
description: Validate or apply promo codes to an eligible order. Use when a customer says a discount or coupon code did not work.
metadata:
  include_tools:
    - apply_coupon
---

# Coupon Help

## Workflow

1. Ask for both the 4-digit order number and the exact promo code.
2. Call `apply_coupon` to check eligibility and apply the discount.
3. If rejected, explain why clearly and remind the customer only one coupon can be used per order.

## Rules

- Never stack two promo codes on the same order.
- Never manually promise a discount if `apply_coupon` rejects the code.
