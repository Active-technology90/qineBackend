# seed_multi_vendor_test.py
import os
import django
from decimal import Decimal

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "qine_backend.settings")
django.setup()

from users.models import CustomUser
from companies.models import Company, Category, SubCategory
from catalog.models import GlobalProduct, CompanyProduct
from cart.models import Cart, CartItem
from orders.services import perform_checkout
from orders.models import MasterOrder, VendorOrder
from payments.models import PaymentAttempt, Payout

def run_demo():
    print("--- 🚀 Qine Superapp Multi-Vendor Demo ---")

    # 1. Setup Categories (Match existing if present)
    consumption, _ = Category.objects.get_or_create(
        slug="consumption-products", 
        defaults={"name": "Consumption Products"}
    )
    grain, _ = SubCategory.objects.get_or_create(
        slug="grain",
        defaults={"category": consumption, "name": "Grain", "item_code": "01"}
    )

    # 2. Setup 2 Different Sister Companies
    company_a, _ = Company.objects.get_or_create(
        slug="samhan-grain", 
        defaults={"name": "ሰምሐን እህል ንግድ (Samhan Grain)", "category": consumption, "sub_category": grain}
    )
    company_b, _ = Company.objects.get_or_create(
        slug="alfan-flour", 
        defaults={"name": "አልፋን የዱቄት ፋብሪካ (Alfan Flour)", "category": consumption, "sub_category": grain}
    )

    # 3. Create a Global Product (Shared between companies)
    premium_wheat, _ = GlobalProduct.objects.get_or_create(
        canonical_title="Premium White Wheat",
        defaults={
            "family": "Grain",
            "category": consumption,
            "sub_category": grain,
            "canonical_description": "High quality wheat for baking."
        }
    )

    # 4. Each company lists the same Global Product with different prices
    listing_a, _ = CompanyProduct.objects.get_or_create(
        company=company_a,
        global_product=premium_wheat,
        sku="SAM-WHEAT-01",
        defaults={
            "title": "Samhan Premium Wheat (1kg)",
            "price": Decimal("150.00"),
            "stock": 100,
            "active": True
        }
    )

    listing_b, _ = CompanyProduct.objects.get_or_create(
        company=company_b,
        global_product=premium_wheat,
        sku="ALF-WHEAT-P1",
        defaults={
            "title": "Alfan Fine Wheat (1kg)",
            "price": Decimal("145.00"),  # Cheaper!
            "stock": 50,
            "active": True
        }
    )

    # 5. Create a Customer and a Multi-Vendor Cart
    user, _ = CustomUser.objects.get_or_create(
        email="test_shopper@example.com",
        defaults={"username": "shopper1"}
    )
    if user.pk is None or not user.password:
        user.set_password("pass1234")
        user.save()

    cart, _ = Cart.objects.get_or_create(user=user)
    cart.items.all().delete() # Start fresh

    # Customer adds product from Company A
    CartItem.objects.create(cart=cart, company_product=listing_a, qty=2, unit_price=listing_a.price)
    # Customer also adds product from Company B
    CartItem.objects.create(cart=cart, company_product=listing_b, qty=3, unit_price=listing_b.price)

    print(f"🛒 Cart created for {user.email}")
    print(f"   Items: {cart.items.count()} different vendors' products.")

    # 6. Perform Checkout
    print("💳 Performing checkout...")
    master_order, _ = perform_checkout(user, cart.id)

    # 7. Verify Results
    print("\n--- ✅ Checkout Results ---")
    print(f"Master Order ID: {master_order.id}")
    print(f"Total Amount: {master_order.total_amount} {master_order.currency}")
    print(f"Status: {master_order.status}")

    vendor_orders = master_order.vendor_orders.all()
    print(f"\nSplit into {vendor_orders.count()} Vendor Orders:")
    for vo in vendor_orders:
        print(f"   - Vendor: {vo.company.name}")
        print(f"     Amount: {vo.amount}")
        print(f"     Status: {vo.status}")
        for item in vo.items.all():
            print(f"       * {item.qty} x {item.title} (SKU: {item.sku})")

    # 8. Simulate Successful Payment
    print("\n💸 Simulating successful payment...")
    attempt = PaymentAttempt.objects.create(
        master_order=master_order,
        gateway="Chapa",
        reference=f"TXN-{master_order.id}",
        amount=master_order.total_amount,
        status="success"
    )
    
    # Manually trigger payout creation (like the webhook would)
    from payments.services import create_payouts_for_master_order
    create_payouts_for_master_order(master_order)
    master_order.status = "paid"
    master_order.save()

    print(f"   Payment confirmed for MasterOrder {master_order.id}")
    
    # 9. Verify Payouts
    print("\n--- 🏦 Payouts Generated ---")
    payouts = Payout.objects.filter(vendor_order__master=master_order)
    for p in payouts:
        print(f"   - Company: {p.company.name}")
        print(f"     Payout Amount: {p.amount}")
        print(f"     Scheduled At: {p.scheduled_at}")

    print("\n--- 🏁 Demo Finished Successfully ---")

if __name__ == "__main__":
    run_demo()
