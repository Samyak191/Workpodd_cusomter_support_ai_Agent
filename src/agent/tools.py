import sqlite3
from datetime import datetime, timedelta
from loguru import logger
from src.database.models import get_connection, DB_PATH


DELIVERY_DAMAGE_PHRASES = [
    "arrived damaged", "arrived broken", "damaged in shipping",
    "damaged during delivery", "box was damaged", "package was damaged",
    "came broken", "arrived cracked", "shipping damage",
]

CUSTOMER_CAUSED_PHRASES = [
    "i dropped", "i broke", "i spilled", "i cracked", "my fault",
    "accidentally dropped", "accidentally broke",
]


def get_customer_by_order(order_id: str) -> dict:
    """Fetch customer and order details from database by order ID."""
    try:
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT 
                c.customer_id, c.name, c.email, c.phone, c.is_vip,
                o.order_id, o.product, o.category, o.purchase_date,
                o.amount, o.status, o.discount_percent
            FROM orders o
            JOIN customers c ON o.customer_id = c.customer_id
            WHERE o.order_id = ?
        """, (order_id,))

        row = cursor.fetchone()
        conn.close()

        if not row:
            return {"error": f"Order {order_id} not found in database."}

        purchase_date = datetime.strptime(row["purchase_date"], "%Y-%m-%d")
        days_since_purchase = (datetime.now() - purchase_date).days

        return {
            "customer_id": row["customer_id"],
            "name": row["name"],
            "email": row["email"],
            "phone": row["phone"],
            "is_vip": bool(row["is_vip"]),
            "order_id": row["order_id"],
            "product": row["product"],
            "category": row["category"],
            "purchase_date": row["purchase_date"],
            "days_since_purchase": days_since_purchase,
            "amount": row["amount"],
            "order_status": row["status"],
            "discount_percent": row["discount_percent"],
        }
    except Exception as e:
        logger.error(f"DB error in get_customer_by_order({order_id}): {e}")
        return {"error": "Database error occurred while looking up the order. Please try again."}


def check_existing_refund(order_id: str) -> dict:
    """Check if a refund request already exists for this order."""
    try:
        conn = get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT * FROM refund_requests 
            WHERE order_id = ?
            ORDER BY created_at DESC
            LIMIT 1
        """, (order_id,))

        row = cursor.fetchone()
        conn.close()

        if not row:
            return {"exists": False}

        return {
            "exists": True,
            "request_id": row["request_id"],
            "status": row["status"],
            "decision": row["decision"],
            "created_at": row["created_at"],
        }
    except Exception as e:
        logger.error(f"DB error in check_existing_refund({order_id}): {e}")
        return {"error": "Database error occurred while checking existing refunds. Please try again."}


def count_recent_refunds(customer_id: str) -> int:
    """Count refund requests made by this customer in the last 6 months."""
    try:
        cutoff = (datetime.now() - timedelta(days=180)).isoformat()
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT COUNT(*) FROM refund_requests
            WHERE customer_id = ? AND created_at >= ?
        """, (customer_id, cutoff))
        count = cursor.fetchone()[0]
        conn.close()
        return count
    except Exception as e:
        logger.error(f"DB error in count_recent_refunds({customer_id}): {e}")
        return 0


def check_refund_eligibility(
    category: str,
    days_since_purchase: int,
    order_status: str,
    discount_percent: float,
    is_vip: bool,
    amount: float,
    reason: str,
    customer_id: str = "",
    item_condition: str = "unknown",  # "unworn_tags_intact" | "used" | "unknown"
) -> dict:
    """
    Check refund eligibility based on policy rules.
    Returns eligibility decision with reason.
    """
    reason_lower = reason.lower()

    # Rule 0: excessive refund requests -> manual review
    recent_refund_count = count_recent_refunds(customer_id) if customer_id else 0
    if recent_refund_count > 3:
        return {
            "eligible": "escalate",
            "reason": f"Customer has {recent_refund_count} refund requests in the past 6 months (>3). Flagged for manual review.",
            "refund_type": "escalate",
        }

    # Rule 1: VIP high value customer
    if is_vip and amount > 50000:
        return {
            "eligible": "escalate",
            "reason": "VIP customer with high-value order. Escalating to human agent.",
            "refund_type": "escalate",
        }

    # Rule 2: Already cancelled
    if order_status == "cancelled":
        return {
            "eligible": False,
            "reason": "Order is already cancelled and refunded.",
            "refund_type": "none",
        }

    # Rule 3: Processing or shipped - can cancel
    if order_status in ["processing", "shipped"]:
        return {
            "eligible": True,
            "reason": "Order has not been delivered yet. Full cancellation and refund approved.",
            "refund_type": "full",
        }

    # Rule 4: Delivery damage vs customer-caused damage (applies to ALL categories)
    is_delivery_damage = any(p in reason_lower for p in DELIVERY_DAMAGE_PHRASES)
    is_customer_caused = any(p in reason_lower for p in CUSTOMER_CAUSED_PHRASES)

    if is_customer_caused:
        return {
            "eligible": False,
            "reason": "Customer-caused damage is not eligible for refund.",
            "refund_type": "none",
        }

    if is_delivery_damage:
        # Policy: must be reported within 48 hours of delivery.
        # Approximated using days_since_purchase (no separate delivery timestamp tracked).
        if days_since_purchase <= 2:
            return {
                "eligible": True,
                "reason": "Item reported damaged during delivery, within the 48-hour reporting window. Full refund approved.",
                "refund_type": "full",
            }
        else:
            return {
                "eligible": False,
                "reason": f"Delivery damage must be reported within 48 hours of delivery. This was reported {days_since_purchase} days after purchase/delivery.",
                "refund_type": "none",
            }

    # Rule 5: Sale items > 20% discount
    if discount_percent > 20:
        return {
            "eligible": False,
            "reason": f"Item was purchased with {discount_percent}% discount (>20%). Sale items are non-refundable.",
            "refund_type": "none",
        }

    # Rule 6: Grocery - non-refundable
    if category.lower() == "grocery":
        return {
            "eligible": False,
            "reason": "Grocery and food items are non-refundable.",
            "refund_type": "none",
        }

    # Rule 7: Books - non-refundable
    if category.lower() in ["books", "media"]:
        return {
            "eligible": False,
            "reason": "Books and media items are non-refundable once delivered.",
            "refund_type": "none",
        }

    # Rule 8: Furniture - 7 day window
    if category.lower() == "furniture":
        if days_since_purchase > 7:
            return {
                "eligible": False,
                "reason": f"Furniture refund window is 7 days. Purchase was {days_since_purchase} days ago.",
                "refund_type": "none",
            }
        return {
            "eligible": True,
            "reason": "Furniture refund approved within 7-day window.",
            "refund_type": "full",
        }

    # Rule 9: Clothing & Apparel - unworn and tags intact
    if category.lower() in ["clothing", "apparel"]:
        if days_since_purchase > 30:
            return {
                "eligible": False,
                "reason": f"Refund window is 30 days. Purchase was {days_since_purchase} days ago.",
                "refund_type": "none",
            }
        if item_condition == "used":
            return {
                "eligible": False,
                "reason": "Item has been worn / tags removed. Clothing must be unworn with tags intact to qualify for refund.",
                "refund_type": "none",
            }
        if item_condition == "unknown":
            return {
                "eligible": "needs_info",
                "reason": "Please confirm the item is unworn with tags still attached before we can process this refund.",
                "refund_type": "pending",
            }
        return {
            "eligible": True,
            "reason": "Clothing item confirmed unworn with tags intact. Full refund approved.",
            "refund_type": "full",
        }

    # Rule 10: Electronics
    if category.lower() == "electronics":
        if days_since_purchase > 30:
            return {
                "eligible": False,
                "reason": f"Electronics refund window is 30 days. Purchase was {days_since_purchase} days ago.",
                "refund_type": "none",
            }
        if "defect" in reason_lower or "manufacturing" in reason_lower or "not working" in reason_lower:
            return {
                "eligible": True,
                "reason": "Manufacturing defect confirmed. Full refund approved.",
                "refund_type": "full",
            }
        if item_condition == "used":
            return {
                "eligible": "partial",
                "reason": "Electronics item has been opened/used. Eligible for partial refund (50%) at agent discretion.",
                "refund_type": "partial",
            }
        if item_condition == "unknown":
            return {
                "eligible": "needs_info",
                "reason": "Please confirm whether the item is unopened and in original packaging.",
                "refund_type": "pending",
            }
        return {
            "eligible": True,
            "reason": "Electronics item confirmed unopened in original packaging. Full refund approved.",
            "refund_type": "full",
        }

    # Rule 11: General 30-day window
    if days_since_purchase > 30:
        return {
            "eligible": False,
            "reason": f"Refund window is 30 days. Purchase was {days_since_purchase} days ago.",
            "refund_type": "none",
        }

    return {
        "eligible": True,
        "reason": "Refund approved within policy window.",
        "refund_type": "full",
    }


def process_refund(
    order_id: str,
    customer_id: str,
    reason: str,
    decision: str,
    decision_reason: str,
    refund_type: str,
) -> dict:
    """Save refund decision to database and return confirmation."""
    import uuid
    try:
        # Guard: don't double-process a resolved refund for this order
        existing = check_existing_refund(order_id)
        if existing.get("exists") and existing.get("status") == "resolved":
            return {"error": f"A refund decision already exists for order {order_id}. Duplicate request denied."}

        conn = get_connection()
        cursor = conn.cursor()

        request_id = f"REF{uuid.uuid4().hex[:8].upper()}"

        cursor.execute("""
            INSERT INTO refund_requests 
            (request_id, order_id, customer_id, reason, status, decision, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            request_id,
            order_id,
            customer_id,
            reason,
            "resolved",
            f"{decision}: {decision_reason}",
            datetime.now().isoformat(),
        ))

        conn.commit()
        conn.close()

        logger.info(f"Refund {decision} for order {order_id} — {decision_reason}")

        return {
            "request_id": request_id,
            "order_id": order_id,
            "decision": decision,
            "refund_type": refund_type,
            "message": decision_reason,
        }
    except Exception as e:
        logger.error(f"DB error in process_refund({order_id}): {e}")
        return {"error": "Database error occurred while saving the refund decision. Please try again."}