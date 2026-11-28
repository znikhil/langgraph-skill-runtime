"""Tools for the customer-support example, backed by an in-memory store.

The tools are owned by the application, not by the skills. A skill can only
*unlock* them by name. Guardrails such as the refund limit live here, in code, so
they hold even if a model ignores its instructions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from langchain_core.tools import BaseTool, tool

TODAY = date(2026, 11, 28)  # fixed so the demo is reproducible
REFUND_WINDOW_DAYS = 30
AUTO_REFUND_LIMIT = 5000  # INR
ELIGIBLE_REASONS = {"damaged", "defective", "wrong_item", "not_as_described"}


@dataclass
class Order:
    id: str
    customer: str
    item: str
    price: int
    status: str  # processing | shipped | delivered
    city: str
    delivered_on: date | None = None
    expected_on: date | None = None
    refunded: int = 0
    address: str = ""


HELP_ARTICLES = {
    "Refund timelines": "Refunds reach UPI and wallets in 1-2 business days, and cards or "
    "net banking in 5-7 business days after they are issued.",
    "Returning an item": "Start a return from My Orders within 30 days of delivery. A courier "
    "picks the item up within 2 days.",
    "Cancelling an order": "Orders can be cancelled free of charge until they ship.",
    "Payment methods": "We accept UPI, credit and debit cards, net banking and cash on delivery "
    "for orders under 10,000 rupees.",
    "Delivery times": "Metro cities get delivery in 2-3 days and other locations in 4-7 days.",
}


STOPWORDS = {"the", "a", "an", "to", "my", "is", "how", "do", "does", "for", "of", "in", "and"}


def _keywords(text: str) -> set[str]:
    words = re.findall(r"[a-z]+", text.lower())
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words} - STOPWORDS


@dataclass
class SupportStore:
    orders: dict[str, Order] = field(default_factory=dict)
    tickets: dict[str, str] = field(default_factory=dict)

    @classmethod
    def sample(cls) -> SupportStore:
        orders = [
            Order("1042", "Asha", "Wireless earbuds", 1499, "delivered", "Pune",
                  delivered_on=date(2026, 11, 27)),
            Order("1043", "Asha", "43-inch 4K TV", 42000, "delivered", "Pune",
                  delivered_on=date(2026, 11, 20)),
            Order("1044", "Asha", "Running shoes", 3200, "processing", "Pune",
                  address="12 MG Road, Pune"),
            Order("1045", "Asha", "Desk lamp", 899, "delivered", "Pune",
                  delivered_on=date(2026, 9, 2)),
        ]  # fmt: skip
        return cls(orders={o.id: o for o in orders})


def make_support_tools(store: SupportStore) -> list[BaseTool]:
    def get(order_id: str) -> Order | None:
        return store.orders.get(order_id.strip().lstrip("#"))

    @tool
    def find_order(order_id: str) -> str:
        """Look up an order by its 4-digit number."""
        order = get(order_id)
        if order is None:
            return f"No order found with number {order_id}."
        lines = [
            f"Order #{order.id}: {order.item}",
            f"Paid: ₹{order.price}, already refunded: ₹{order.refunded}",
            f"Status: {order.status}, city: {order.city}",
        ]
        if order.delivered_on:
            lines.append(f"Delivered on: {order.delivered_on.isoformat()}")
        if order.expected_on:
            lines.append(f"Expected on: {order.expected_on.isoformat()}")
        return "\n".join(lines)

    @tool
    def issue_refund(order_id: str, amount: int, reason: str) -> str:
        """Refund an amount in rupees. reason: damaged, defective, wrong_item, not_as_described."""
        order = get(order_id)
        if order is None:
            return f"REFUSED: no order {order_id}."
        if reason not in ELIGIBLE_REASONS:
            return f"REFUSED: reason must be one of {sorted(ELIGIBLE_REASONS)}."
        if order.status != "delivered" or order.delivered_on is None:
            return "REFUSED: only delivered orders can be refunded."
        age = (TODAY - order.delivered_on).days
        if age > REFUND_WINDOW_DAYS:
            return f"REFUSED: delivered {age} days ago; the window is {REFUND_WINDOW_DAYS} days."
        remaining = order.price - order.refunded
        if amount <= 0 or amount > remaining:
            return f"REFUSED: amount must be between 1 and ₹{remaining}."
        if amount > AUTO_REFUND_LIMIT:
            return (
                f"APPROVAL REQUIRED: ₹{amount} is above the automatic limit of "
                f"₹{AUTO_REFUND_LIMIT}. Create a ticket for a refund specialist."
            )
        order.refunded += amount
        return f"REFUNDED ₹{amount} for order #{order.id} ({reason})."

    @tool
    def create_ticket(order_id: str, summary: str) -> str:
        """Escalate to a human specialist. Returns a ticket id."""
        ticket_id = f"TCK-{1001 + len(store.tickets)}"
        store.tickets[ticket_id] = f"#{order_id}: {summary}"
        return f"Created {ticket_id}. A specialist will reply within 24 hours."

    @tool
    def search_help_articles(query: str) -> str:
        """Search the help centre and return the most relevant articles."""
        # A tiny keyword search standing in for your real retriever / vector store.
        words = _keywords(query)
        scored = sorted(
            (
                (len(words & _keywords(f"{title} {body}")), title)
                for title, body in HELP_ARTICLES.items()
            ),
            reverse=True,
        )
        hits = [title for score, title in scored[:2] if score > 0]
        if not hits:
            return "No matching articles."
        return "\n\n".join(f"## {title}\n{HELP_ARTICLES[title]}" for title in hits)

    @tool
    def change_delivery_address(order_id: str, new_address: str) -> str:
        """Change the delivery address of an order that has not shipped yet."""
        order = get(order_id)
        if order is None:
            return f"REFUSED: no order {order_id}."
        if order.status != "processing":
            return f"REFUSED: order is already {order.status}."
        order.address = new_address
        return f"Delivery address for #{order.id} updated."

    return [find_order, issue_refund, create_ticket, search_help_articles, change_delivery_address]
