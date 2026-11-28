---
name: bulk-orders
description: Handle B2B and wholesale purchase inquiries for 20 or more units. Use when a business customer asks for bulk discounts or corporate quotes.
metadata:
  include_tools:
    - request_bulk_quote
---

# Bulk Orders

## Workflow

1. Confirm the product name, desired quantity (minimum 20 units), and company name.
2. Call `request_bulk_quote` to submit the inquiry to the B2B sales desk.
3. Inform the customer that a sales representative will reply within 48 business hours.

## Rules

- Quantities under 20 units do not qualify for wholesale pricing; direct them to regular checkout.
- Never quote custom discount percentages on behalf of the B2B sales team.
