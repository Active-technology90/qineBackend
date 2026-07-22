# qine_backend/seed_portfolio.py
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "qine_backend.settings")
django.setup()

from companies.models import Category, SubCategory, Company


def run():
    portfolio = [
        {
            "name": "Consumption Products", "name_am": "የፍጆታ ምርቶች",
            "code": "1", "order": 1,
            "subcategories": [
                {"name": "Grain", "name_am": "እህል", "code": "01", "companies": [
                    {"name": "Semhan Grain Trade", "name_am": "ሰምሐን እህል ንግድ", "type": "brand"}
                ]},
                {"name": "Food", "name_am": "ምግብ", "code": "02", "companies": [
                    {"name": "Mari Bread and Cake", "name_am": "ማሪ ዳቦና ኬክ", "type": "brand"},
                    {"name": "Ehlif Food and Drink", "name_am": "እህሊፍ ምግብና መጠጥ", "type": "brand"},
                    {"name": "Ehlif Coffee", "name_am": "እህሊፍ ቡና", "type": "brand"},
                    {"name": "Kers Injera Production", "name_am": "ቅርስ እንጀራ ማምረቻ", "type": "brand"},
                    {"name": "Mena Cafe and Restaurant", "name_am": "መና ካፌና ሬስቶራንት", "type": "store"},
                    {"name": "Tiyash Honey", "name_am": "ጢያሽ ማር", "type": "brand"},
                    {"name": "Silvas Oil Production", "name_am": "ሲልቫስ ዘይት ማምረቻ", "type": "factory"},
                ]},
                {"name": "Flour", "name_am": "ዱቄት", "code": "03", "companies": [
                    {"name": "Hawlet Flour Production", "name_am": "ሐውለት ዱቄት ማምረቻ", "type": "brand"},
                    {"name": "Alfan Flour Factory", "name_am": "አልፋን የዱቄት ፋብሪካ", "type": "brand"},
                ]},
                {"name": "Balitina", "name_am": "ባልትና", "code": "04", "companies": [
                    {"name": "Fetih Balitina and Spices", "name_am": "ፈትህ ባልትናና ቅመማ ቅመም", "type": "brand"}
                ]},
                {"name": "Cleaning", "name_am": "ጽዳት", "code": "05", "companies": [
                    {"name": "Fidana Chemical Detergent Producer", "name_am": "ፊዳና የኬሚካል ዲተርጀንት አምራች", "type": "brand"}
                ]},
                {"name": "Supermarket", "name_am": "ሱፐርማርኬት", "code": "06", "companies": [
                    {"name": "Yasin Consumption Product Trade", "name_am": "ያሲን የፍጆታ ምርት ንግድ", "type": "store"}
                ]},
                {"name": "Fruit and Vegetable", "name_am": "አትክልትና ፍራፍሬ", "code": "07", "companies": [
                    {"name": "Nyala Fruit and Vegetable", "name_am": "ኒያላ አትክልትና ፍራፍሬ", "type": "store"}
                ]},
            ]
        },
        {
            "name": "Cloth and Garment", "name_am": "ልብስና ጨርቃጨርቅ",
            "code": "2", "order": 2,
            "subcategories": [
                {"name": "Leather Products", "name_am": "የቆዳ ውጤቶች", "code": "08", "companies": [
                    {"name": "Mahber Leather and Leather Products", "name_am": "ማህበር ቆዳ እና የቆዳ ውጤቶች", "type": "brand"}
                ]},
                {"name": "Garment", "name_am": "ጋርመንት", "code": "09", "companies": [
                    {"name": "Kidusi Garment", "name_am": "ቅዱስ ጋርመንት", "type": "brand"},
                    {"name": "Malko Garment", "name_am": "ማልኮ ጋርመንት", "type": "brand"},
                ]},
                {"name": "Traditional Cloth", "name_am": "ባህል ልብስ", "code": "10", "companies": [
                    {"name": "Nuredin Traditional Cloth and Tailoring", "name_am": "ኑረዲን ባህል ልብስ እና ስፌት", "type": "brand"}
                ]},
            ]
        },
        {
            "name": "Education and Media", "name_am": "ትምህርትና ሚዲያ",
            "code": "3", "order": 3,
            "subcategories": [
                {"name": "Media", "name_am": "ሚዲያ", "code": "11", "companies": [
                    {"name": "Mekdim Photo Studio and Event Organizer", "name_am": "መቅድም ፎቶ ስቱዲዮና ኩነት አዘጋጅ", "type": "service"},
                    {"name": "Abura Media", "name_am": "አቡራ ሚዲያ", "type": "brand"},
                ]},
                {"name": "Stationary", "name_am": "ስቴሽነሪ", "code": "12", "companies": [
                    {"name": "Edmas Publisher and Paper Production", "name_am": "እድማስ አሳታሚና የወረቀት ምርት", "type": "store"}
                ]},
                {"name": "Printing", "name_am": "ህትመት", "code": "13", "companies": [
                    {"name": "Lomins Printing Service", "name_am": "ሎሚንስ የህትመት አገልግሎት", "type": "service"}
                ]},
                {"name": "Education", "name_am": "ትምህርት", "code": "14", "companies": [
                    {"name": "Iglass School", "name_am": "ኢግላስ ትምህርት ቤት", "type": "service"},
                    {"name": "Fanos Education and Training", "name_am": "ፋኖስ ትምህርትና ስልጠና", "type": "service"},
                ]},
                {"name": "Kids", "name_am": "ህጻናት", "code": "15", "companies": [
                    {"name": "Selam Kids Care", "name_am": "ሰላም ህጻናት እንክብካቤ", "type": "service"},
                    {"name": "Mereh Kids Entertainment", "name_am": "መርህ ህጻናት መዝናኛ", "type": "service"},
                ]},
            ]
        },
        {
            "name": "Furniture and Construction", "name_am": "ቤትና ህንጻ",
            "code": "4", "order": 4,
            "subcategories": [
                {"name": "Furniture", "name_am": "ፈርኒቸር", "code": "16", "companies": [
                    {"name": "Wasab Woodwork", "name_am": "ዋሳብ የእንጨት ስራ", "type": "brand"}
                ]},
                {"name": "Construction", "name_am": "ኮንስትራክሽን", "code": "17", "companies": [
                    {"name": "Selas Building Contractor", "name_am": "ሰላስ ህንጻ ተቋራጭ", "type": "service"},
                    {"name": "Anadolu Manufacturing Materials Supplier", "name_am": "አናዶሉ የማምረቻ እቃዎች አቅራቢ", "type": "store"},
                    {"name": "Mayaka Brick Production", "name_am": "ማያካ ጡብ ማምረቻ", "type": "factory"},
                ]},
                {"name": "Engineering", "name_am": "ኢንጂነሪንግ", "code": "18", "companies": [
                    {"name": "Tito Engineering", "name_am": "ቲቶ ኢንጂነሪንግ", "type": "service"}
                ]},
            ]
        },
        {
            "name": "Agro", "name_am": "አግሮ",
            "code": "5", "order": 5,
            "subcategories": [
                {"name": "Animal", "name_am": "እንስሳት", "code": "19", "companies": [
                    {"name": "Niqas Animal Feed Processing", "name_am": "ኒቃስ የእንስሳት መኖ ማቀነባበሪያ", "type": "factory"},
                    {"name": "Elias Cow Breeding Center", "name_am": "ኤሊያስ የላም እርባታ ማእከል", "type": "store"},
                    {"name": "Hussein Poultry and Product", "name_am": "ሁሴን የዶሮና ምርት", "type": "store"},
                ]},
                {"name": "Dairy", "name_am": "ወተት", "code": "20", "companies": [
                    {"name": "Niqas Milk and Milk Products Processing", "name_am": "ኒቃስ የወተትና የወተት ውጤቶች ማቀነባበሪያ", "type": "factory"}
                ]},
            ]
        },
        {
            "name": "Health and Transport", "name_am": "ጤናና ትራንስፖርት",
            "code": "6", "order": 6,
            "subcategories": [
                {"name": "Health", "name_am": "ጤና", "code": "21", "companies": [
                    {"name": "Elinon Health Examination Center", "name_am": "ኤሊኖን የጤና ምርመራ ማእከል", "type": "service"},
                    {"name": "Kolya Medicine and Medical Equipment", "name_am": "ኮልያ መድሃኒትና የህክምና መሳሪያዎች አስመጪ እና አከፋፋይ", "type": "store"},
                ]},
                {"name": "Transport", "name_am": "ትራንስፖርት", "code": "22", "companies": [
                    {"name": "Hafifi Transport and Logistics", "name_am": "ሐፊፊ ትራንስፖርትና ሎጅስቲክስ", "type": "service"}
                ]},
            ]
        }
    ]

    for cat_data in portfolio:
        cat, created = Category.objects.get_or_create(
            code=cat_data["code"],
            defaults={
                "name": cat_data["name"],
                "name_am": cat_data["name_am"],
                "slug": cat_data["name"].lower().replace(" and ", "-").replace(" & ", "-").replace(" ", "-"),
                "order": cat_data["order"],
            }
        )
        if created:
            print(f"  [+] Category: {cat.name}")

        for sub_data in cat_data["subcategories"]:
            sub, created = SubCategory.objects.get_or_create(
                item_code=sub_data["code"],
                defaults={
                    "category": cat,
                    "name": sub_data["name"],
                    "name_am": sub_data["name_am"],
                    "slug": sub_data["name"].lower().replace(" and ", "-").replace(" & ", "-").replace(" ", "-"),
                }
            )
            if created:
                print(f"    [+] SubCategory: {sub.name} ({sub.item_code})")

            for comp_data in sub_data["companies"]:
                slug = comp_data["name"].lower().replace(" and ", "-").replace(" & ", "-").replace(" ", "-").replace(",", "")
                # Truncate slug if too long
                if len(slug) > 50:
                    slug = slug[:50].rstrip("-")

                comp, created = Company.objects.get_or_create(
                    slug=slug,
                    defaults={
                        "name": comp_data["name"],
                        "name_am": comp_data["name_am"],
                        "category": cat,
                        "sub_category": sub,
                        "business_type": comp_data["type"],
                    }
                )
                if created:
                    print(f"      [+] Company: {comp.name} [{comp.business_type}]")

    total = Company.objects.count()
    print(f"\nTotal companies in database: {total}")
    print("[OK] Qine Portfolio seeded successfully!")


if __name__ == "__main__":
    run()
