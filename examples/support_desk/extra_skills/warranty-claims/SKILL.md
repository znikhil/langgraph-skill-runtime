---
name: warranty-claims
description: Open manufacturer warranty claims for electronics that fail after the 30-day return window. Use for warranty repairs or replacements.
metadata:
  include_tools:
    - find_order
    - file_warranty_claim
    - create_ticket
---

# Warranty Claims

## Workflow

1. Call `find_order` to confirm the item was delivered and check the delivery date.
2. Electronics carry a 1-year manufacturer warranty from the delivery date.
3. Ask the customer for the device serial number before calling `file_warranty_claim`.
4. If the customer cannot locate the serial number, escalate via `create_ticket`.

## Rules

- Physical or liquid damage is not covered under standard warranty.
- Do not issue a cash refund under this workflow; warranty claims cover repair or replacement only.
