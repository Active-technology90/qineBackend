# orders/services.py
from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from datetime import timedelta

from catalog.models import CompanyProduct
from .models import MasterOrder, VendorOrder, OrderItem
from inventory.models import InventoryReservation
from cart.models import Cart


RESERVATION_TTL_MINUTES = 15


def calculate_haversine_distance(lat1, lon1, lat2, lon2):
    """
    Calculate great-circle distance between two points on Earth in kilometers.
    Supports Decimal, float, or string inputs. Returns float distance.
    """
    import math
    if lat1 is None or lon1 is None or lat2 is None or lon2 is None:
        return 0.0
    try:
        lat1, lon1, lat2, lon2 = map(math.radians, [float(lat1), float(lon1), float(lat2), float(lon2)])
    except (ValueError, TypeError):
        return 0.0

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = math.sin(dlat / 2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2)**2
    c = 2 * math.asin(math.sqrt(a))
    
    # Earth radius ~6371 km
    return 6371.0 * c


def perform_checkout(user, cart_id, shipping_data=None, reservation_ttl_minutes=RESERVATION_TTL_MINUTES,
                     payment_method="chapa", fulfillment_type="delivery"):
    """
    Create MasterOrder, VendorOrders, OrderItems and InventoryReservations.
    Calculates tax per company based on their ERCA tax_type registration.
    
    shipping_data: dict with recipient_name, shipping_phone, shipping_address_text, shipping_address_id
    Returns (master_order, reservation_uuid_list).
    Raises ValueError on validation failures (empty cart, insufficient stock, price change).
    """
    from .models import ShippingAddress
    cart = Cart.objects.prefetch_related("items__company_product").get(id=cart_id)
    items = list(cart.items.select_related("company_product__company"))

    if not items:
        raise ValueError("Cart is empty.")

    reservation_uuids = []

    with transaction.atomic():
        recipient_name = ""
        shipping_phone = ""
        shipping_address_text = ""
        shipping_address_ref = None
        shipping_lat = None
        shipping_lon = None

        if fulfillment_type == "delivery":
            recipient_name = shipping_data.get("recipient_name") or ""
            shipping_phone = shipping_data.get("recipient_phone") or ""
            shipping_address_text = shipping_data.get("shipping_address_text") or ""
            
            addr_id = shipping_data.get("shipping_address_id")
            if addr_id:
                addr = ShippingAddress.objects.get(id=addr_id)
                shipping_address_ref = addr
                recipient_name = addr.recipient_name
                shipping_phone = addr.phone_number
                addr_parts = [addr.city, addr.sub_city, addr.woreda, addr.house_number]
                shipping_address_text = ", ".join([str(p).strip() for p in addr_parts if p and str(p).strip()])
                shipping_lat = addr.latitude
                shipping_lon = addr.longitude

        master = MasterOrder.objects.create(
            user=user,
            fulfillment_type=fulfillment_type,
            payment_method=payment_method,
            recipient_name=recipient_name,
            shipping_phone=shipping_phone,
            shipping_address_text=shipping_address_text,
            shipping_address_ref=shipping_address_ref,
            total_amount=Decimal("0.00"),
            delivery_fee=Decimal("0.00"),
            currency="ETB",
            status="pending",
        )


        vendor_orders = {}
        grand_total = Decimal("0.00")

        for item in items:
            # Lock product row to prevent concurrent stock issues
            cp = CompanyProduct.objects.select_for_update().get(pk=item.company_product.pk)

            # Price change check
            if Decimal(item.unit_price) != cp.price:
                raise ValueError(
                    f"Price for '{cp.title}' has changed. Please refresh your cart."
                )

            # Stock check
            if cp.stock < item.qty:
                raise ValueError(
                    f"Insufficient stock for '{cp.title}' (available: {cp.stock})."
                )

            # Decrement stock immediately (reservation holds it)
            cp.stock -= item.qty
            cp.save(update_fields=["stock"])

            # Create inventory reservation (15-min TTL)
            expires_at = timezone.now() + timedelta(minutes=reservation_ttl_minutes)
            res = InventoryReservation.objects.create(
                company_product=cp,
                qty=item.qty,
                expires_at=expires_at,
                cart=cart,
                committed=False,
            )
            reservation_uuids.append(str(res.reservation_uuid))

            # Create VendorOrder for this company if first item from them
            company = cp.company
            if company.id not in vendor_orders:
                vendor_delivery_fee = Decimal("0.00")
                if fulfillment_type == "delivery" and shipping_lat is not None and shipping_lon is not None:
                    if company.latitude is not None and company.longitude is not None:
                        dist = calculate_haversine_distance(
                            shipping_lat, shipping_lon,
                            company.latitude, company.longitude
                        )
                        vendor_delivery_fee = (Decimal(str(dist)) * company.delivery_fee_per_km).quantize(Decimal("0.01"))

                vendor_orders[company.id] = VendorOrder.objects.create(
                    master=master,
                    company=company,
                    subtotal=Decimal("0.00"),
                    tax_amount=Decimal("0.00"),
                    amount=Decimal("0.00"),
                    delivery_fee=vendor_delivery_fee,
                    status="pending",
                )
            vo = vendor_orders[company.id]

            # ── Tax calculation ──────────────────────────────────────
            item_subtotal = cp.price * item.qty
            tax_rate = company.tax_rate          # Decimal from Company.tax_rate property
            item_tax = (item_subtotal * tax_rate / Decimal("100")).quantize(Decimal("0.01"))
            item_total = item_subtotal + item_tax
            # ─────────────────────────────────────────────────────────

            # Create OrderItem snapshot
            OrderItem.objects.create(
                vendor_order=vo,
                title=cp.title,
                sku=cp.sku,
                unit_price=cp.price,           # pre-tax unit price
                qty=item.qty,
                tax_rate=tax_rate,             # e.g. 15.00
                tax_amount=item_tax,           # e.g. 22.50
                product_reference=cp,
                reservation=res,
            )

            # Accumulate vendor totals (excluding delivery fee during loop)
            vo.subtotal += item_subtotal
            vo.tax_amount += item_tax
            vo.amount += item_total
            vo.save(update_fields=["subtotal", "tax_amount", "amount"])

            grand_total += item_total

        # Apply delivery fees to VendorOrder total amount and save
        total_delivery_fee = Decimal("0.00")
        for vo in vendor_orders.values():
            vo.amount += vo.delivery_fee
            vo.save(update_fields=["amount", "delivery_fee"])
            total_delivery_fee += vo.delivery_fee

        master.delivery_fee = total_delivery_fee
        master.total_amount = grand_total + total_delivery_fee
        master.save(update_fields=["delivery_fee", "total_amount"])

        # Clear cart after successful order creation
        cart.items.all().delete()

        # Notify vendors of brand-new COD orders. Prepaid orders (chapa/bank)
        # notify vendors only once payment is confirmed — see confirm_vendor_order().
        if payment_method == "cod":
            from notifications.services import notify_many_on_commit
            from notifications.recipients import company_staff_users
            for vo in vendor_orders.values():
                notify_many_on_commit(
                    "vendororder.new",
                    company_staff_users(vo.company),
                    context={
                        "order_id": vo.id,
                        "company": vo.company.name,
                        "amount": f"{vo.amount:.2f}",
                        "currency": "ETB",
                    },
                    dedup_key=f"vendororder.new:{vo.id}",
                )

    return master, reservation_uuids
def generate_tax_invoices(master):
    """
    Generate a TaxInvoice record for every VendorOrder after successful payment or confirmation.
    Invoice number format: QINE-YYYY-{5-digit-sequence}
    """
    from .models import TaxInvoice
    from django.db import IntegrityError
    import logging
    logger = logging.getLogger(__name__)

    year = timezone.now().year
    
    # Safely determine the highest existing sequence to prevent gaps
    last_invoice = TaxInvoice.objects.filter(
        invoice_number__startswith=f"QINE-{year}-"
    ).order_by("-invoice_number").first()

    if last_invoice:
        try:
            seq_str = last_invoice.invoice_number.split("-")[-1]
            next_seq = int(seq_str) + 1
        except (ValueError, IndexError):
            next_seq = TaxInvoice.objects.filter(invoice_number__startswith=f"QINE-{year}-").count() + 1
    else:
        next_seq = 1

    for vendor_order in master.vendor_orders.prefetch_related("items").select_related("company").all():
        # Skip if invoice already exists (idempotent)
        if hasattr(vendor_order, "tax_invoice"):
            continue

        company = vendor_order.company
        customer = master.user
        customer_name = f"{customer.first_name} {customer.last_name}".strip() or customer.email

        max_retries = 10
        for attempt in range(max_retries):
            invoice_number = f"QINE-{year}-{next_seq:05d}"
            try:
                # Use a savepoint to catch IntegrityError without breaking the parent transaction
                with transaction.atomic():
                    TaxInvoice.objects.create(
                        vendor_order=vendor_order,
                        invoice_number=invoice_number,
                        company_name=company.name,
                        company_tin=company.tin_number,
                        company_vat_number=company.vat_registration_number,
                        company_address=company.address,
                        tax_type=company.tax_type,
                        customer_name=customer_name,
                        subtotal=vendor_order.subtotal,
                        tax_rate=company.tax_rate,
                        tax_amount=vendor_order.tax_amount,
                        total=vendor_order.amount,
                        currency=master.currency,
                    )
                logger.info("Tax invoice %s created for VendorOrder %s", invoice_number, vendor_order.id)
                next_seq += 1
                break
            except IntegrityError:
                # Race condition: another thread just created this sequence. Increment and retry.
                logger.warning("Invoice collision on %s, retrying...", invoice_number)
                next_seq += 1
                if attempt == max_retries - 1:
                    logger.error("Could not generate a unique invoice number after %d tries.", max_retries)
                    raise


def confirm_vendor_order(vendor_order):
    """
    Transition a VendorOrder to 'confirmed'.
    Commits inventory reservations and generates tax invoices.
    """
    if vendor_order.status == "confirmed":
        return

    with transaction.atomic():
        vendor_order.status = "confirmed"
        vendor_order.save(update_fields=["status"])
        
        # 1. Commit reservations
        for item in vendor_order.items.select_related("reservation").all():
            if item.reservation and not item.reservation.committed:
                item.reservation.mark_committed()
        
        # 2. Generate tax invoices for the whole master order if not already done
        # (Usually invoices are generated once per VendorOrder)
        generate_tax_invoices(vendor_order.master)

        # 3. Notify the vendor's staff that a (now paid) order is ready to prepare.
        from notifications.services import notify_many_on_commit
        from notifications.recipients import company_staff_users
        notify_many_on_commit(
            "vendororder.new",
            company_staff_users(vendor_order.company),
            context={
                "order_id": vendor_order.id,
                "company": vendor_order.company.name,
                "amount": f"{vendor_order.amount:.2f}",
                "currency": vendor_order.master.currency,
            },
            dedup_key=f"vendororder.new:{vendor_order.id}",
        )
