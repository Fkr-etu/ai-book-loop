from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from typing import Any

import stripe
from psycopg_pool import ConnectionPool

from book_loop.domain.models import SubscriptionPlan
from book_loop.infrastructure.config import Settings
from book_loop.infrastructure.database.postgres import _PostgresConnectionAdapter


PAID_SUBSCRIPTION_STATUSES = {"active", "trialing"}


def _idempotency_key(operation: str, user_id: str, operation_key: str) -> str:
    scope = "\0".join(("book-loop", operation, user_id, operation_key))
    return f"book-loop-{hashlib.sha256(scope.encode('utf-8')).hexdigest()}"


class StripeBillingRepository:
    """Persistence adapter for Stripe-owned billing metadata."""

    def __init__(self, database_url: str | ConnectionPool, *, min_size: int = 1, max_size: int = 10, timeout: float = 30.0) -> None:
        self._connection = _PostgresConnectionAdapter(database_url, min_size=min_size, max_size=max_size, timeout=timeout)
        self._connection.execute("""
            ALTER TABLE users ADD COLUMN IF NOT EXISTS stripe_customer_id TEXT;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS stripe_subscription_id TEXT;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS subscription_status TEXT NOT NULL DEFAULT 'inactive';
            ALTER TABLE users ADD COLUMN IF NOT EXISTS subscription_current_period_end TIMESTAMPTZ;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS subscription_cancel_at_period_end BOOLEAN NOT NULL DEFAULT FALSE;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS stripe_latest_event_created TIMESTAMPTZ;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS stripe_latest_event_id TEXT;
            CREATE UNIQUE INDEX IF NOT EXISTS ux_users_stripe_customer_id ON users(stripe_customer_id) WHERE stripe_customer_id IS NOT NULL;
            CREATE UNIQUE INDEX IF NOT EXISTS ux_users_stripe_subscription_id ON users(stripe_subscription_id) WHERE stripe_subscription_id IS NOT NULL;
            CREATE TABLE IF NOT EXISTS stripe_webhook_events (
                event_id TEXT PRIMARY KEY,
                event_type TEXT NOT NULL,
                received_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """)

    def get_customer_id(self, user_id: str) -> str | None:
        row = self._connection.execute("SELECT stripe_customer_id FROM users WHERE id = %s", (user_id,)).fetchone()
        return row["stripe_customer_id"] if row else None

    def get_subscription_status(self, user_id: str) -> str:
        row = self._connection.execute("SELECT subscription_status FROM users WHERE id = %s", (user_id,)).fetchone()
        return str(row["subscription_status"]) if row else "inactive"

    def get_billing_state(self, user_id: str) -> dict[str, Any]:
        row = self._connection.execute(
            """
            SELECT plan, subscription_status, subscription_current_period_end,
                   subscription_cancel_at_period_end, stripe_customer_id,
                   stripe_subscription_id
            FROM users WHERE id = %s
            """,
            (user_id,),
        ).fetchone()
        if not row:
            raise ValueError("User not found")
        return dict(row)

    def set_customer_id(self, user_id: str, customer_id: str) -> None:
        self._connection.execute("UPDATE users SET stripe_customer_id = %s WHERE id = %s", (customer_id, user_id))

    def record_event(self, event_id: str, event_type: str) -> bool:
        row = self._connection.execute(
            "INSERT INTO stripe_webhook_events(event_id, event_type) VALUES(%s, %s) ON CONFLICT(event_id) DO NOTHING RETURNING event_id",
            (event_id, event_type),
        ).fetchone()
        return row is not None

    def apply_subscription(self, *, customer_id: str, subscription_id: str | None, status: str, plan: SubscriptionPlan, current_period_end: datetime | None, cancel_at_period_end: bool) -> None:
        self._connection.execute(
            """
            UPDATE users
            SET stripe_subscription_id = %s,
                subscription_status = %s,
                subscription_current_period_end = %s,
                subscription_cancel_at_period_end = %s,
                plan = %s
            WHERE stripe_customer_id = %s
            """,
            (subscription_id, status, current_period_end, cancel_at_period_end, plan.value, customer_id),
        )

    def apply_subscription_event(
        self,
        *,
        event_id: str,
        event_type: str,
        event_created: datetime,
        customer_id: str,
        subscription_id: str | None,
        status: str,
        plan: SubscriptionPlan,
        current_period_end: datetime | None,
        cancel_at_period_end: bool,
    ) -> bool:
        """Atomically record a webhook and apply it only if it is the newest.

        The event marker and entitlement update share one transaction. If the
        entitlement update fails, the event marker is rolled back so Stripe can
        safely retry the webhook. Stale events are recorded without changing
        the newer entitlement state.
        """
        with self._connection.transaction():
            row = self._connection.execute(
                "INSERT INTO stripe_webhook_events(event_id, event_type) VALUES(%s, %s) ON CONFLICT(event_id) DO NOTHING RETURNING event_id",
                (event_id, event_type),
            ).fetchone()
            if row is None:
                return False

            user = self._connection.execute(
                """
                SELECT stripe_latest_event_created, stripe_latest_event_id
                FROM users WHERE stripe_customer_id = %s FOR UPDATE
                """,
                (customer_id,),
            ).fetchone()
            if user is None:
                raise ValueError("Stripe customer is not linked to a Book Loop user")

            latest_created = user["stripe_latest_event_created"]
            latest_id = user["stripe_latest_event_id"] or ""
            if latest_created is not None and (event_created, event_id) <= (latest_created, latest_id):
                return False

            updated = self._connection.execute(
                """
                UPDATE users
                SET stripe_subscription_id = %s,
                    subscription_status = %s,
                    subscription_current_period_end = %s,
                    subscription_cancel_at_period_end = %s,
                    plan = %s,
                    stripe_latest_event_created = %s,
                    stripe_latest_event_id = %s
                WHERE stripe_customer_id = %s
                """,
                (
                    subscription_id,
                    status,
                    current_period_end,
                    cancel_at_period_end,
                    plan.value,
                    event_created,
                    event_id,
                    customer_id,
                ),
            )
            if updated.rowcount != 1:
                raise ValueError("Stripe customer is not linked to a Book Loop user")
        return True

    def close(self) -> None:
        self._connection.close()


class StripeBillingService:
    def __init__(self, settings: Settings, repository: StripeBillingRepository) -> None:
        self.settings = settings
        self.repository = repository
        stripe.api_key = settings.stripe_secret_key

    def get_billing_state(self, *, user_id: str) -> dict[str, Any]:
        state = self.repository.get_billing_state(user_id)
        period_end = state.get("subscription_current_period_end")
        state["subscription_current_period_end"] = period_end.isoformat() if period_end else None
        state.pop("stripe_customer_id", None)
        state.pop("stripe_subscription_id", None)
        return state

    def _price_id(self, plan: SubscriptionPlan, billing_cycle: str) -> str:
        prices = {
            (SubscriptionPlan.CREATOR, "monthly"): self.settings.stripe_creator_monthly_price_id,
            (SubscriptionPlan.CREATOR, "yearly"): self.settings.stripe_creator_yearly_price_id,
            (SubscriptionPlan.PRO, "monthly"): self.settings.stripe_pro_monthly_price_id,
            (SubscriptionPlan.PRO, "yearly"): self.settings.stripe_pro_yearly_price_id,
        }
        price_id = prices.get((plan, billing_cycle), "")
        if not price_id:
            raise ValueError(f"Stripe price is not configured for {plan.value}/{billing_cycle}")
        return price_id

    def create_checkout_session(
        self,
        *,
        user_id: str,
        email: str,
        plan: SubscriptionPlan,
        billing_cycle: str,
        idempotency_key: str | None = None,
    ) -> str:
        if plan is SubscriptionPlan.FREE:
            raise ValueError("Free plan does not require checkout")
        if billing_cycle not in {"monthly", "yearly"}:
            raise ValueError("billing_cycle must be monthly or yearly")
        if not self.settings.stripe_secret_key:
            raise RuntimeError("Stripe is not configured")
        if self.repository.get_subscription_status(user_id) in PAID_SUBSCRIPTION_STATUSES:
            raise ValueError("An active Stripe subscription already exists; use the billing portal to change it")

        customer_id = self.repository.get_customer_id(user_id)
        if not customer_id:
            customer = stripe.Customer.create(
                email=email,
                metadata={"user_id": user_id},
                idempotency_key=_idempotency_key("customer", user_id, "default"),
            )
            customer_id = customer.id
            self.repository.set_customer_id(user_id, customer_id)

        session = stripe.checkout.Session.create(
            mode="subscription",
            customer=customer_id,
            client_reference_id=user_id,
            line_items=[{"price": self._price_id(plan, billing_cycle), "quantity": 1}],
            metadata={"user_id": user_id, "plan": plan.value, "billing_cycle": billing_cycle},
            subscription_data={"metadata": {"user_id": user_id, "plan": plan.value}},
            success_url=self.settings.stripe_success_url,
            cancel_url=self.settings.stripe_cancel_url,
            idempotency_key=_idempotency_key(
                "checkout", user_id, idempotency_key or f"{plan.value}:{billing_cycle}"
            ),
        )
        if not session.url:
            raise RuntimeError("Stripe did not return a checkout URL")
        return session.url

    def create_portal_session(self, *, user_id: str, idempotency_key: str | None = None) -> str:
        customer_id = self.repository.get_customer_id(user_id)
        if not customer_id:
            raise ValueError("No Stripe customer exists for this user")
        session = stripe.billing_portal.Session.create(
            customer=customer_id,
            return_url=self.settings.stripe_portal_return_url,
            idempotency_key=_idempotency_key("portal", user_id, idempotency_key or customer_id),
        )
        if not session.url:
            raise RuntimeError("Stripe did not return a portal URL")
        return session.url

    def handle_webhook(self, payload: bytes, signature: str) -> None:
        if not self.settings.stripe_webhook_secret:
            raise RuntimeError("Stripe webhook secret is not configured")
        event = stripe.Webhook.construct_event(payload, signature, self.settings.stripe_webhook_secret)
        event_type = event["type"]
        event_created = datetime.fromtimestamp(event["created"], tz=timezone.utc)
        data: Any = event["data"]["object"]

        if event_type == "checkout.session.completed":
            subscription_id = data.get("subscription")
            customer_id = data.get("customer")
            if subscription_id and customer_id:
                subscription = stripe.Subscription.retrieve(subscription_id)
                self._apply_subscription_event(
                    event_id=event["id"],
                    event_type=event_type,
                    event_created=event_created,
                    subscription=subscription,
                    customer_id=customer_id,
                )
            return
        if event_type in {"customer.subscription.created", "customer.subscription.updated", "customer.subscription.deleted"}:
            self._apply_subscription_event(
                event_id=event["id"],
                event_type=event_type,
                event_created=event_created,
                subscription=data,
                customer_id=data.get("customer"),
            )
            return

        self.repository.record_event(event["id"], event_type)

    def _apply_subscription_event(
        self,
        *,
        event_id: str,
        event_type: str,
        event_created: datetime,
        subscription: Any,
        customer_id: str | None,
    ) -> None:
        if not customer_id:
            raise ValueError("Stripe subscription webhook has no customer")
        status = str(subscription.get("status", "inactive"))
        items = subscription.get("items", {}).get("data", [])
        price_id = items[0].get("price", {}).get("id") if items else None
        plan = self._plan_for_price(price_id) if status in PAID_SUBSCRIPTION_STATUSES else SubscriptionPlan.FREE
        period_end = subscription.get("current_period_end")
        current_period_end = datetime.fromtimestamp(period_end, tz=timezone.utc) if period_end else None
        self.repository.apply_subscription_event(
            event_id=event_id,
            event_type=event_type,
            event_created=event_created,
            customer_id=customer_id,
            subscription_id=subscription.get("id"),
            status=status,
            plan=plan,
            current_period_end=current_period_end,
            cancel_at_period_end=bool(subscription.get("cancel_at_period_end", False)),
        )

    def _apply_subscription(self, subscription: Any, *, customer_id: str | None) -> None:
        if not customer_id:
            return
        status = str(subscription.get("status", "inactive"))
        items = subscription.get("items", {}).get("data", [])
        price_id = items[0].get("price", {}).get("id") if items else None
        plan = self._plan_for_price(price_id) if status in PAID_SUBSCRIPTION_STATUSES else SubscriptionPlan.FREE
        period_end = subscription.get("current_period_end")
        self.repository.apply_subscription(
            customer_id=customer_id,
            subscription_id=subscription.get("id"),
            status=status,
            plan=plan,
            current_period_end=datetime.fromtimestamp(period_end, tz=timezone.utc) if period_end else None,
            cancel_at_period_end=bool(subscription.get("cancel_at_period_end", False)),
        )

    def _plan_for_price(self, price_id: str | None) -> SubscriptionPlan:
        if price_id in {self.settings.stripe_creator_monthly_price_id, self.settings.stripe_creator_yearly_price_id}:
            return SubscriptionPlan.CREATOR
        if price_id in {self.settings.stripe_pro_monthly_price_id, self.settings.stripe_pro_yearly_price_id}:
            return SubscriptionPlan.PRO
        return SubscriptionPlan.FREE
