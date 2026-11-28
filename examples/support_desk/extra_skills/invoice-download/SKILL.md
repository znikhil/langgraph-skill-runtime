---
name: invoice-download
description: Retrieve a GST tax invoice PDF for an order. Use when a customer asks for a bill, receipt, or GST invoice.
metadata:
  include_tools:
    - find_order
    - get_invoice
---

# Invoice Download

## Workflow

1. Call `find_order` to verify the order exists.
2. Ask if the customer needs a business GSTIN added to the invoice.
3. Call `get_invoice` and share the download link.

## Rules

- GSTIN cannot be changed once an order is older than 30 days.
- Never edit or fabricate invoice totals; only share what `get_invoice` returns.
