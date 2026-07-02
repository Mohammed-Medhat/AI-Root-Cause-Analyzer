"""
billing/stripe_client.py — Stripe checkout + webhook + subscription status.
"""

import os
import stripe
from dotenv import load_dotenv

load_dotenv()

stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "")
PRICE_ID_PRO = os.getenv("STRIPE_PRICE_ID_PRO", "")
WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")
APP_BASE_URL = os.getenv("APP_BASE_URL", "http://localhost:8000")


def create_checkout_session(user_email: str) -> str:
    """
    Create a Stripe Checkout session for the Pro plan.

    Returns:
        The checkout URL to redirect the user to.

    Raises:
        stripe.error.StripeError on API failure.
    """
    session = stripe.checkout.Session.create(
        mode="subscription",
        payment_method_types=["card"],
        customer_email=user_email,
        line_items=[{"price": PRICE_ID_PRO, "quantity": 1}],
        success_url=f"{APP_BASE_URL}/?upgrade=success",
        cancel_url=f"{APP_BASE_URL}/?upgrade=cancelled",
        metadata={"user_email": user_email},
    )
    return session.url


def handle_webhook(payload: bytes, sig_header: str) -> dict:
    """
    Process a Stripe webhook event.

    Returns:
        dict with { event_type, user_email, action } or { event_type: "ignored" }
    """
    try:
        event = stripe.Webhook.construct_event(payload, sig_header, WEBHOOK_SECRET)
    except stripe.error.SignatureVerificationError:
        raise ValueError("Invalid Stripe webhook signature")

    event_type = event["type"]

    if event_type in ("customer.subscription.created", "customer.subscription.updated"):
        customer_id = event["data"]["object"]["customer"]
        customer = stripe.Customer.retrieve(customer_id)
        email = customer.get("email", "")
        status = event["data"]["object"]["status"]
        return {"event_type": event_type, "user_email": email, "action": "activate" if status == "active" else "deactivate"}

    if event_type == "customer.subscription.deleted":
        customer_id = event["data"]["object"]["customer"]
        customer = stripe.Customer.retrieve(customer_id)
        email = customer.get("email", "")
        return {"event_type": event_type, "user_email": email, "action": "deactivate"}

    return {"event_type": "ignored"}
