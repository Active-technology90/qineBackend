# notifications/registry.py
"""
Event registry: maps each notification event key to its target client app and
its bilingual (English / Amharic) title & body templates.

Templates are rendered with str.format(**context). An optional `data` callable
builds the deep-link payload from the same context.

Phase 1 will add the real order-lifecycle events here. Phase 0 ships one test
event so the pipeline can be exercised end-to-end.
"""


class UnknownEvent(Exception):
    """Raised when notify() is called with an event not in the registry."""


REGISTRY = {
    "test.ping": {
        "target_app": "customer",
        "title_en": "Test notification",
        "body_en": "Hello {name}, your notifications are working.",
        "title_am": "የሙከራ ማሳወቂያ",
        "body_am": "ሰላም {name}፣ ማሳወቂያዎችዎ እየሰሩ ናቸው።",
        "data": lambda ctx: {"type": "test"},
    },

    # ── Customer app ──────────────────────────────────────────────
    "order.paid": {
        "target_app": "customer",
        "title_en": "Payment received",
        "body_en": "Your payment for order #{order_id} ({total} {currency}) was received. "
                   "We'll keep you posted as your items are prepared.",
        "title_am": "ክፍያ ተቀብለናል",
        "body_am": "ለትዕዛዝ #{order_id} ({total} {currency}) ክፍያዎ ተቀብለናል። "
                   "እቃዎችዎ ሲዘጋጁ እናሳውቅዎታለን።",
        "data": lambda ctx: {
            **ctx,
            "type": "order",
            "order_id": ctx.get("order_id"),
        },
    },
    "order.payment_failed": {
        "target_app": "customer",
        "title_en": "Payment not approved",
        "body_en": "Your payment for order #{order_id} could not be approved. Please try again.",
        "title_am": "ክፍያ አልጸደቀም",
        "body_am": "ለትዕዛዝ #{order_id} ክፍያዎ ሊጸድቅ አልቻለም። እባክዎ እንደገና ይሞክሩ።",
        "data": lambda ctx: {
            **ctx,
            "type": "order",
            "order_id": ctx.get("order_id"),
        },
    },
    "vendororder.preparing": {
        "target_app": "customer",
        "title_en": "Your order is being prepared",
        "body_en": "{company} is now preparing your order #{order_id}.",
        "title_am": "ትዕዛዝዎ እየተዘጋጀ ነው",
        "body_am": "{company} ትዕዛዝዎን #{order_id} እያዘጋጀ ነው።",
        "data": lambda ctx: {
            **ctx,
            "type": "order",
            "vendor_order_id": ctx.get("order_id"),
            "order_id": ctx.get("master_order_id"),
        },
    },
    "delivery.out_for_delivery": {
        "target_app": "customer",
        "title_en": "Out for delivery",
        "body_en": "Your order from {company} is out for delivery.",
        "title_am": "ለማድረስ ወጥቷል",
        "body_am": "ከ{company} የመጣው ትዕዛዝዎ ለማድረስ ወጥቷል።",
        "data": lambda ctx: {
            **ctx,
            "type": "delivery",
            "vendor_order_id": ctx.get("order_id"),
            "order_id": ctx.get("master_order_id"),
        },
    },
    "delivery.delivered": {
        "target_app": "customer",
        "title_en": "Delivered",
        "body_en": "Your order from {company} has been delivered. Enjoy!",
        "title_am": "ተደርሷል",
        "body_am": "ከ{company} የመጣው ትዕዛዝዎ ደርሷል። ይደሰቱበት!",
        "data": lambda ctx: {
            **ctx,
            "type": "delivery",
            "vendor_order_id": ctx.get("order_id"),
            "order_id": ctx.get("master_order_id"),
        },
    },

    # ── Admin dashboard (vendor staff) ────────────────────────────
    "vendororder.new": {
        "target_app": "admin",
        "title_en": "New order",
        "body_en": "New order #{order_id} for {company} — {amount} {currency}.",
        "title_am": "አዲስ ትዕዛዝ",
        "body_am": "ለ{company} አዲስ ትዕዛዝ #{order_id} — {amount} {currency}።",
        "data": lambda ctx: {"type": "vendor_order", "vendor_order_id": ctx["order_id"]},
    },

    # ── Delivery app ──────────────────────────────────────────────
    "delivery.assigned": {
        "target_app": "delivery",
        "title_en": "New delivery assigned",
        "body_en": "You've been assigned delivery of order #{order_id} from {company}.",
        "title_am": "አዲስ ማድረስ ተመድቧል",
        "body_am": "ከ{company} የትዕዛዝ #{order_id} ማድረስ ተመድቦልዎታል።",
        "data": lambda ctx: {
            "type": "delivery",
            "vendor_order_id": ctx["order_id"],
            "tracking_id": ctx.get("tracking_id", ""),
        },
    },
}


def render(event, context, language="en"):
    """
    Resolve an event into (target_app, title, body, data).

    Raises UnknownEvent if the event is not registered.
    """
    spec = REGISTRY.get(event)
    if spec is None:
        raise UnknownEvent(event)

    lang = "am" if language == "am" else "en"
    title = spec[f"title_{lang}"].format(**context)
    body = spec[f"body_{lang}"].format(**context)

    data_fn = spec.get("data")
    data = data_fn(context) if callable(data_fn) else {}
    data = {**data, "event": event}
    return spec["target_app"], title, body, data
