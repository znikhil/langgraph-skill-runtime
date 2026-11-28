---
name: refunds
description: Check refund eligibility and issue refunds for damaged, defective or wrong items. Use when a customer asks for a refund or money back.
metadata:
  include_tools:
    - find_order
    - issue_refund
    - create_ticket
---

# Refunds

## Workflow

1. Before the first refund in a conversation, read `references/refund-policy.md`.
2. Call `find_order` to confirm the order is `delivered` and to get the delivery date.
3. Check eligibility against the policy: refund window, eligible reason and
   non-refundable categories.
4. The refund amount is the price of the affected item. It can never exceed what
   was paid minus anything already refunded.
5. Call `issue_refund`. Refunds up to the automatic limit are processed instantly.
6. If `issue_refund` says approval is required, call `create_ticket` with a one-line
   summary. Give the customer the ticket id and say a specialist replies within
   24 hours.

## Rules

- Never promise a refund before `issue_refund` has succeeded.
- Never split one refund into smaller amounts to get under the automatic limit.
- For damaged or defective items, apologise once. Do not ask for photos for
  refunds under the automatic limit.
- Always tell the customer how long the money takes to arrive.
