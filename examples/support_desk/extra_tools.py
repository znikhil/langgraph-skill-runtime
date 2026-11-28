"""Additional e-commerce support tools used for the 15-skill scale benchmark."""

from __future__ import annotations

from langchain_core.tools import BaseTool, tool


def make_extra_tools() -> list[BaseTool]:
    """Return 11 realistic support tools to pair with the 11 extra skills."""

    @tool
    def cancel_order(order_id: str, reason: str) -> str:
        """Cancel an order that is still in processing status."""
        return f"Order #{order_id} cancelled (reason: {reason})."

    @tool
    def file_warranty_claim(order_id: str, issue: str, serial_number: str) -> str:
        """Open a manufacturer warranty claim for a delivered electronics item."""
        return f"Warranty claim WTY-{order_id} opened for serial {serial_number}: {issue}."

    @tool
    def get_invoice(order_id: str, gstin: str = "") -> str:
        """Generate a PDF tax invoice link for a completed order."""
        suffix = f" with GSTIN {gstin}" if gstin else ""
        return f"Invoice ready for order #{order_id}{suffix}: https://store.example/inv/{order_id}.pdf"

    @tool
    def check_loyalty_points(customer_email: str) -> str:
        """Look up a customer's loyalty points balance and tier."""
        return f"{customer_email}: 1,240 points (Silver tier). 100 points = ₹25."

    @tool
    def apply_coupon(order_id: str, code: str) -> str:
        """Apply a promotional coupon code to an eligible processing order."""
        return f"Coupon {code!r} is not valid for order #{order_id} (expired or minimum not met)."

    @tool
    def check_gift_card(card_code: str) -> str:
        """Check the remaining balance and expiry date of a gift card."""
        return f"Gift card {card_code}: balance ₹500, expires 2027-06-30."

    @tool
    def track_shipment(order_id: str) -> str:
        """Fetch live courier tracking milestones for a shipped order."""
        return f"Order #{order_id}: No active courier tracking events available."

    @tool
    def schedule_return_pickup(order_id: str, pickup_date: str, time_slot: str) -> str:
        """Schedule a courier return pickup (morning or evening slot)."""
        return f"Return pickup for #{order_id} scheduled on {pickup_date} ({time_slot})."

    @tool
    def pause_subscription(subscription_id: str, pause_days: int) -> str:
        """Pause a recurring delivery subscription for 15, 30, or 60 days."""
        return f"Subscription {subscription_id} paused for {pause_days} days."

    @tool
    def report_fraud(order_id: str, details: str) -> str:
        """Flag an order for unauthorized charge or account takeover review."""
        return f"Fraud case FRD-{order_id} logged and card hold requested: {details}."

    @tool
    def request_bulk_quote(item_name: str, quantity: int, company_name: str) -> str:
        """Request B2B wholesale pricing for orders of 20+ units."""
        return (
            f"Bulk quote requested for {quantity}x {item_name} ({company_name}). "
            "Sales replies in 48h."
        )

    return [
        cancel_order,
        file_warranty_claim,
        get_invoice,
        check_loyalty_points,
        apply_coupon,
        check_gift_card,
        track_shipment,
        schedule_return_pickup,
        pause_subscription,
        report_fraud,
        request_bulk_quote,
    ]
