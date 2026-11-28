---
name: gift-cards
description: Check gift card balances, expiry dates, and redemption rules. Use when a customer asks about a gift card or voucher.
metadata:
  include_tools:
    - check_gift_card
---

# Gift Cards

## Workflow

1. Ask for the 16-character gift card code (never ask for the PIN).
2. Call `check_gift_card` and report the remaining balance and expiry date.
3. Remind the customer that gift cards are non-refundable and cannot be exchanged for cash.

## Rules

- Never ask for or log a gift card PIN.
- Lost or stolen gift cards cannot be reissued once redeemed.
