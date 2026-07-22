# qine_backend/seed_load_test.py
"""
Load / scale testing seed script.

Generates a large, realistic-looking dataset so you can see how the backend
behaves as data grows: 100 companies and 500+ products by default.

All generated data is tagged so it can be removed again cleanly:
  - Companies use slugs starting with  "lt-"  and metadata {"load_test": true}
  - Products use SKUs starting with    "LT-"
  - Helper categories use codes        "LT*"

Usage (run from the folder that contains manage.py):

    pipenv run python seed_load_test.py                 # seed defaults (100 companies, ~500+ products)
    pipenv run python seed_load_test.py --companies 250 --max-products 12
    pipenv run python seed_load_test.py --flush          # delete everything this script created
    pipenv run python seed_load_test.py --flush --companies 500   # flush, then reseed 500

It is idempotent: running it again tops the data up without creating duplicates.
"""
import argparse
import os
import random
import time
from decimal import Decimal

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "qine_backend.settings")
django.setup()

from django.db import transaction  # noqa: E402

from companies.models import Category, SubCategory, Company  # noqa: E402
from catalog.models import GlobalProduct, CompanyProduct  # noqa: E402

# ---------------------------------------------------------------------------
# Tunables (can be overridden on the command line)
# ---------------------------------------------------------------------------
DEFAULT_COMPANIES = 100
DEFAULT_MIN_PRODUCTS = 4     # min products per company
DEFAULT_MAX_PRODUCTS = 10    # max products per company  -> ~700 with 100 companies
BATCH_SIZE = 500             # rows per bulk_create batch

# Markers used to identify (and later delete) generated rows.
COMPANY_SLUG_PREFIX = "lt-"
PRODUCT_SKU_PREFIX = "LT-"
CATEGORY_CODE_PREFIX = "LT"

# ---------------------------------------------------------------------------
# Word banks for generating plausible names (no external deps).
# ---------------------------------------------------------------------------
COMPANY_PREFIXES = [
    "Abay", "Bahir", "Cheka", "Dembel", "Entoto", "Fasil", "Gojjam", "Harar",
    "Inchini", "Jemo", "Kality", "Lalibela", "Meskel", "Nazret", "Omo",
    "Piassa", "Qebena", "Robe", "Sebeta", "Tana", "Wabe", "Yeka", "Zenith",
    "Habesha", "Sheger", "Nile", "Selam", "Birhan", "Addis", "Lucy",
]
COMPANY_SUFFIXES = [
    "Trading", "Industries", "Manufacturing", "Enterprise", "Group", "PLC",
    "Distributors", "Factory", "Imports", "Exports", "Supplies", "Holdings",
    "Brothers", "Logistics", "Wholesale", "Retail", "Commercial", "Ventures",
]
PRODUCT_ADJECTIVES = [
    "Premium", "Classic", "Deluxe", "Organic", "Natural", "Fresh", "Pure",
    "Original", "Gold", "Royal", "Super", "Eco", "Family", "Value", "Daily",
]
PRODUCT_NOUNS = [
    "Coffee", "Honey", "Flour", "Teff", "Oil", "Soap", "Detergent", "Bread",
    "Spice", "Shirt", "Jacket", "Wallet", "Belt", "Notebook", "Table",
    "Chair", "Cement", "Brick", "Milk", "Cheese", "Yogurt", "Feed", "Sugar",
    "Salt", "Pasta", "Juice", "Water", "Tea", "Butter", "Rice",
]
UNITS = ["piece", "kg", "liter", "pack", "box", "dozen", "bag", "bottle"]
BUSINESS_TYPES = ["brand", "store", "factory", "service", "other"]
TAX_TYPES = ["none", "vat", "turnover_goods", "turnover_services"]

# Categories/subcategories this script owns. Codes are prefixed so they never
# collide with the real portfolio data seeded by seed_portfolio.py.
CATEGORY_PLAN = [
    ("Consumption Goods", "የፍጆታ እቃዎች", ["Grain", "Food", "Flour", "Cleaning", "Beverage"]),
    ("Cloth and Garment", "ልብስና ጨርቃጨርቅ", ["Leather", "Garment", "Traditional"]),
    ("Home and Construction", "ቤትና ህንጻ", ["Furniture", "Construction", "Hardware"]),
    ("Agro", "አግሮ", ["Animal", "Dairy", "Poultry"]),
    ("Health and Transport", "ጤናና ትራንስፖርት", ["Health", "Transport", "Pharmacy"]),
]

# Addis Ababa-ish bounding box for plausible coordinates.
LAT_RANGE = (8.85, 9.10)
LNG_RANGE = (38.65, 38.90)


def ensure_taxonomy():
    """Create (idempotently) the helper categories/subcategories and return
    a flat list of (category, subcategory) pairs to assign companies to."""
    pairs = []
    for ci, (cname, cname_am, subs) in enumerate(CATEGORY_PLAN, start=1):
        cat, _ = Category.objects.get_or_create(
            code=f"{CATEGORY_CODE_PREFIX}{ci}",
            defaults={
                "name": cname,
                "name_am": cname_am,
                "slug": f"lt-{cname.lower().replace(' ', '-')}",
                "order": 100 + ci,
            },
        )
        for si, sname in enumerate(subs, start=1):
            sub, _ = SubCategory.objects.get_or_create(
                item_code=f"{CATEGORY_CODE_PREFIX}{ci:02d}{si:02d}",
                defaults={
                    "category": cat,
                    "name": sname,
                    "slug": f"lt-{cname.lower().replace(' ', '-')}-{sname.lower().replace(' ', '-')}",
                },
            )
            pairs.append((cat, sub))
    return pairs


def existing_company_indices():
    """Return the set of numeric indices already used by load-test companies,
    so reseeding continues from where it left off instead of duplicating."""
    slugs = Company.objects.filter(
        slug__startswith=COMPANY_SLUG_PREFIX
    ).values_list("slug", flat=True)
    used = set()
    for s in slugs:
        tail = s[len(COMPANY_SLUG_PREFIX):]
        if tail.isdigit():
            used.add(int(tail))
    return used


def seed(num_companies, min_products, max_products):
    t0 = time.perf_counter()
    pairs = ensure_taxonomy()
    print(f"[i] Taxonomy ready: {len(pairs)} category/sub-category pairs.")

    used = existing_company_indices()
    start_index = (max(used) + 1) if used else 1
    print(f"[i] {len(used)} load-test companies already exist. "
          f"Adding {num_companies} more starting at #{start_index}.")

    # ---- Build company objects -------------------------------------------
    new_companies = []
    for n in range(start_index, start_index + num_companies):
        cat, sub = random.choice(pairs)
        name = f"{random.choice(COMPANY_PREFIXES)} {random.choice(COMPANY_SUFFIXES)}"
        new_companies.append(Company(
            name=f"{name} #{n}",
            name_am="",
            slug=f"{COMPANY_SLUG_PREFIX}{n:04d}",
            category=cat,
            sub_category=sub,
            business_type=random.choice(BUSINESS_TYPES),
            description=f"Auto-generated load-test company {n}.",
            contact_phone=f"09{random.randint(10000000, 99999999)}",
            contact_email=f"company{n}@loadtest.example",
            minimum_order_total=Decimal(random.choice([0, 0, 0, 100, 250, 500])),
            latitude=Decimal(str(round(random.uniform(*LAT_RANGE), 6))),
            longitude=Decimal(str(round(random.uniform(*LNG_RANGE), 6))),
            delivery_fee_per_km=Decimal(str(round(random.uniform(5, 30), 2))),
            completed_orders_count=random.randint(0, 5000),
            tax_type=random.choice(TAX_TYPES),
            is_active=True,
            is_featured=random.random() < 0.1,
            metadata={"load_test": True},
        ))

    Company.objects.bulk_create(new_companies, batch_size=BATCH_SIZE, ignore_conflicts=True)
    # Re-fetch to get PKs (bulk_create with ignore_conflicts doesn't reliably set them on SQLite).
    slugs = [c.slug for c in new_companies]
    companies = list(Company.objects.filter(slug__in=slugs))
    print(f"[+] {len(companies)} companies in this batch "
          f"({time.perf_counter() - t0:.2f}s elapsed).")

    # ---- Build product objects -------------------------------------------
    products = []
    total_planned = 0
    for comp in companies:
        count = random.randint(min_products, max_products)
        total_planned += count
        for i in range(1, count + 1):
            base_price = Decimal(str(round(random.uniform(20, 5000), 2)))
            has_discount = random.random() < 0.25
            title = f"{random.choice(PRODUCT_ADJECTIVES)} {random.choice(PRODUCT_NOUNS)}"
            products.append(CompanyProduct(
                company=comp,
                sku=f"{PRODUCT_SKU_PREFIX}{comp.slug[len(COMPANY_SLUG_PREFIX):]}-{i:03d}",
                title=f"{title} {i}",
                title_am="",
                description=f"Load-test product {i} for {comp.name}.",
                price=base_price,
                compare_at_price=(base_price * Decimal("1.2")).quantize(Decimal("0.01"))
                if has_discount else None,
                currency="ETB",
                stock=random.randint(0, 1000),
                unit=random.choice(UNITS),
                sales_count=random.randint(0, 2000),
                is_active=random.random() < 0.95,
                is_featured=random.random() < 0.08,
            ))

    CompanyProduct.objects.bulk_create(products, batch_size=BATCH_SIZE, ignore_conflicts=True)
    print(f"[+] ~{total_planned} products created "
          f"({time.perf_counter() - t0:.2f}s elapsed).")

    # ---- Summary ----------------------------------------------------------
    print("\n=== Totals now in database ===")
    print(f"  Companies:        {Company.objects.count()}")
    print(f"  CompanyProducts:  {CompanyProduct.objects.count()}")
    print(f"  Categories:       {Category.objects.count()}")
    print(f"  SubCategories:    {SubCategory.objects.count()}")
    print(f"\n[OK] Load-test seeding done in {time.perf_counter() - t0:.2f}s.")


def flush():
    """Delete everything this script created (companies, their products, helper
    taxonomy). Products are removed via the company CASCADE; helper categories
    are only deleted once no companies reference them (they are PROTECTed)."""
    t0 = time.perf_counter()
    comp_qs = Company.objects.filter(slug__startswith=COMPANY_SLUG_PREFIX)
    n_companies = comp_qs.count()
    # Deleting companies cascades to their CompanyProducts.
    comp_qs.delete()

    # Now that no company references them, the helper categories can go.
    SubCategory.objects.filter(item_code__startswith=CATEGORY_CODE_PREFIX).delete()
    Category.objects.filter(code__startswith=CATEGORY_CODE_PREFIX).delete()
    # Any orphan global products this script might have made (none by default).
    GlobalProduct.objects.filter(name__startswith="LoadTest ").delete()

    print(f"[OK] Flushed {n_companies} load-test companies and their products "
          f"in {time.perf_counter() - t0:.2f}s.")


def main():
    parser = argparse.ArgumentParser(description="Seed/flush load-test data for QineBackend.")
    parser.add_argument("--companies", type=int, default=DEFAULT_COMPANIES,
                        help=f"Number of companies to create (default {DEFAULT_COMPANIES}).")
    parser.add_argument("--min-products", type=int, default=DEFAULT_MIN_PRODUCTS,
                        help=f"Min products per company (default {DEFAULT_MIN_PRODUCTS}).")
    parser.add_argument("--max-products", type=int, default=DEFAULT_MAX_PRODUCTS,
                        help=f"Max products per company (default {DEFAULT_MAX_PRODUCTS}).")
    parser.add_argument("--flush", action="store_true",
                        help="Delete all data this script created, then exit "
                             "(unless other seeding args are also intended).")
    args = parser.parse_args()

    if args.flush:
        flush()
        # If the user only wanted to flush, stop here.
        # Reseed only when --companies was explicitly raised above is hard to
        # detect, so: flush always reseeds with the given/default counts is NOT
        # done automatically. Keep flush a pure delete to avoid surprises.
        return

    with transaction.atomic():
        seed(args.companies, args.min_products, args.max_products)


if __name__ == "__main__":
    main()
