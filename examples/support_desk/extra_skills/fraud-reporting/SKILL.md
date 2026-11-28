---
name: fraud-reporting
description: Handle unauthorized orders, unrecognized charges, or suspected account takeover. Use when a customer reports fraud or an order they did not place.
metadata:
  include_tools:
    - find_order
    - report_fraud
    - create_ticket
---

# Fraud Reporting

## Workflow

1. Call `find_order` to confirm the order details without revealing any saved address or payment info.
2. Call `report_fraud` with a concise summary of the customer's report.
3. Escalate immediately via `create_ticket` so the trust-and-safety team reviews within 4 hours.
4. Advise the customer to reset their password and enable 2FA.

## Rules

- Treat every unauthorized-charge report as urgent; never issue a normal refund instead of `report_fraud`.
- Never disclose the delivery address or card details on a suspected fraud order.
