# qine_backend/seed_products.py
"""
Seed sample products for testing the complete customer flow.
Run: pipenv run python seed_products.py
"""
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "qine_backend.settings")
django.setup()

from decimal import Decimal
from catalog.models import GlobalProduct, CompanyProduct
from companies.models import Company, Category, SubCategory


def run():
    products_data = [
        # Grain
        {"company": "semhan-grain-trade", "products": [
            {"sku": "SGT-001", "title": "Premium Wheat", "title_am": "ፕሪሚየም ስንዴ", "price": "150.00", "stock": 200, "unit": "kg"},
            {"sku": "SGT-002", "title": "White Teff", "title_am": "ነጭ ጤፍ", "price": "280.00", "stock": 150, "unit": "kg"},
            {"sku": "SGT-003", "title": "Red Teff", "title_am": "ቀይ ጤፍ", "price": "250.00", "stock": 180, "unit": "kg"},
        ]},
        # Food - Mari Bread
        {"company": "mari-bread-and-cake", "products": [
            {"sku": "MBC-001", "title": "White Bread", "title_am": "ነጭ ዳቦ", "price": "50.00", "stock": 100, "unit": "piece"},
            {"sku": "MBC-002", "title": "Whole Wheat Bread", "title_am": "ሙሉ ስንዴ ዳቦ", "price": "65.00", "stock": 80, "unit": "piece"},
            {"sku": "MBC-003", "title": "Birthday Cake (Medium)", "title_am": "የልደት ኬክ (መካከለኛ)", "price": "800.00", "stock": 10, "unit": "piece"},
            {"sku": "MBC-004", "title": "Chocolate Croissant", "title_am": "ቸኮሌት ክሮሰንት", "price": "35.00", "stock": 50, "unit": "piece"},
        ]},
        # Food - Ehlif
        {"company": "ehlif-food-and-drink", "products": [
            {"sku": "EFD-001", "title": "Shiro Powder", "title_am": "ሽሮ", "price": "120.00", "stock": 300, "unit": "kg"},
            {"sku": "EFD-002", "title": "Berbere Spice Mix", "title_am": "በርበሬ", "price": "200.00", "stock": 250, "unit": "kg"},
        ]},
        # Food - Ehlif Coffee
        {"company": "ehlif-coffee", "products": [
            {"sku": "EC-001", "title": "Yirgacheffe Coffee Beans", "title_am": "ይርጋጨፌ ቡና", "price": "450.00", "stock": 100, "unit": "kg"},
            {"sku": "EC-002", "title": "Sidamo Coffee Beans", "title_am": "ሲዳሞ ቡና", "price": "400.00", "stock": 120, "unit": "kg"},
            {"sku": "EC-003", "title": "Ground Coffee (250g)", "title_am": "የተፈጨ ቡና", "price": "180.00", "stock": 200, "unit": "pack"},
        ]},
        # Flour - Hawlet
        {"company": "hawlet-flour-production", "products": [
            {"sku": "HFP-001", "title": "Premium White Flour (5kg)", "title_am": "ፕሪሚየም ነጭ ዱቄት", "price": "180.00", "stock": 500, "unit": "pack"},
            {"sku": "HFP-002", "title": "Self-Rising Flour (2kg)", "title_am": "ራሱን የሚያነሳ ዱቄት", "price": "95.00", "stock": 300, "unit": "pack"},
        ]},
        # Flour - Alfan (SAME products, different prices for price comparison)
        {"company": "alfan-flour-factory", "products": [
            {"sku": "AFF-001", "title": "Premium White Flour (5kg)", "title_am": "ፕሪሚየም ነጭ ዱቄት", "price": "165.00", "stock": 400, "unit": "pack"},
            {"sku": "AFF-002", "title": "Self-Rising Flour (2kg)", "title_am": "ራሱን የሚያነሳ ዱቄት", "price": "88.00", "stock": 250, "unit": "pack"},
        ]},
        # Honey
        {"company": "tiyash-honey", "products": [
            {"sku": "TH-001", "title": "Pure Natural Honey (1kg)", "title_am": "ንጹህ ተፈጥሯዊ ማር", "price": "350.00", "stock": 60, "unit": "piece"},
            {"sku": "TH-002", "title": "Honeycomb (500g)", "title_am": "የማር ሰም", "price": "500.00", "stock": 30, "unit": "piece"},
        ]},
        # Oil
        {"company": "silvas-oil-production", "products": [
            {"sku": "SOP-001", "title": "Sunflower Oil (3L)", "title_am": "የሱፍ ዘይት", "price": "280.00", "stock": 200, "unit": "piece"},
            {"sku": "SOP-002", "title": "Cooking Oil (5L)", "title_am": "የምግብ ማብሰያ ዘይት", "price": "420.00", "stock": 150, "unit": "piece"},
        ]},
        # Cleaning
        {"company": "fidana-chemical-detergent-producer", "products": [
            {"sku": "FCD-001", "title": "Liquid Dish Soap (1L)", "title_am": "ፈሳሽ ሳሙና", "price": "85.00", "stock": 500, "unit": "piece"},
            {"sku": "FCD-002", "title": "Laundry Detergent (3kg)", "title_am": "የልብስ ዲተርጀንት", "price": "220.00", "stock": 300, "unit": "pack"},
            {"sku": "FCD-003", "title": "Floor Cleaner (2L)", "title_am": "የወለል ማጽጃ", "price": "150.00", "stock": 200, "unit": "piece"},
        ]},
        # Leather
        {"company": "mahber-leather-and-leather-products", "products": [
            {"sku": "MLP-001", "title": "Leather Wallet", "title_am": "የቆዳ ቦርሳ", "price": "450.00", "stock": 50, "unit": "piece"},
            {"sku": "MLP-002", "title": "Leather Belt", "title_am": "የቆዳ ቀበቶ", "price": "380.00", "stock": 40, "unit": "piece"},
            {"sku": "MLP-003", "title": "Leather Handbag", "title_am": "የቆዳ የእጅ ቦርሳ", "price": "1200.00", "stock": 20, "unit": "piece"},
        ]},
        # Garment - Kidusi
        {"company": "kidusi-garment", "products": [
            {"sku": "KG-001", "title": "Cotton T-Shirt", "title_am": "የጥጥ ቲሸርት", "price": "280.00", "stock": 100, "unit": "piece"},
            {"sku": "KG-002", "title": "Formal Shirt", "title_am": "መደበኛ ሸሚዝ", "price": "550.00", "stock": 60, "unit": "piece"},
        ]},
        # Furniture
        {"company": "wasab-woodwork", "products": [
            {"sku": "WW-001", "title": "Coffee Table (Wood)", "title_am": "የቡና ጠረጴዛ", "price": "3500.00", "stock": 10, "unit": "piece"},
            {"sku": "WW-002", "title": "Bookshelf (3-Tier)", "title_am": "የመጽሐፍ መደርደሪያ", "price": "4200.00", "stock": 8, "unit": "piece"},
        ]},
        # Medicine
        {"company": "kolya-medicine-and-medical-equipment", "products": [
            {"sku": "KME-001", "title": "First Aid Kit", "title_am": "የመጀመሪያ እርዳታ ኪት", "price": "650.00", "stock": 100, "unit": "piece"},
            {"sku": "KME-002", "title": "Digital Thermometer", "title_am": "ዲጂታል ቴርሞሜትር", "price": "380.00", "stock": 80, "unit": "piece"},
        ]},
    ]

    # Create GlobalProducts for items sold by multiple companies (flour)
    gp_white_flour, _ = GlobalProduct.objects.get_or_create(
        name="Premium White Flour (5kg)",
        defaults={
            "name_am": "ፕሪሚየም ነጭ ዱቄት",
            "description": "High-quality white flour for baking and cooking",
            "category": Category.objects.get(code="1"),
            "sub_category": SubCategory.objects.get(item_code="03"),
        }
    )
    gp_sr_flour, _ = GlobalProduct.objects.get_or_create(
        name="Flour (2kg)",
        defaults={
            "name_am": "ዱቄት",
            "description": "Flour for making injera and bread",
            "category": Category.objects.get(code="1"),
            "sub_category": SubCategory.objects.get(item_code="03"),
        }
    )

    # SKU to GlobalProduct mapping
    global_map = {
        "HFP-001": gp_white_flour, "AFF-001": gp_white_flour,
        "HFP-002": gp_sr_flour, "AFF-002": gp_sr_flour,
    }

    created_count = 0
    for entry in products_data:
        try:
            company = Company.objects.get(slug=entry["company"])
        except Company.DoesNotExist:
            print(f"  [SKIP] Company not found: {entry['company']}")
            continue

        for p in entry["products"]:
            gp = global_map.get(p["sku"])
            _, created = CompanyProduct.objects.get_or_create(
                company=company,
                sku=p["sku"],
                defaults={
                    "title": p["title"],
                    "title_am": p.get("title_am", ""),
                    "price": Decimal(p["price"]),
                    "stock": p["stock"],
                    "unit": p.get("unit", "piece"),
                    "global_product": gp,
                    "is_active": True,
                }
            )
            if created:
                print(f"  [+] {company.name}: {p['title']} ({p['price']} ETB)")
                created_count += 1

    total = CompanyProduct.objects.count()
    print(f"\nCreated {created_count} new products. Total: {total}")
    print("[OK] Product seeding complete!")


if __name__ == "__main__":
    run()
