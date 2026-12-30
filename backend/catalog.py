"""What the shop sells and the calendar it trades in."""
from datetime import date

# category -> product type -> (brand, low price, high price, variants)
CATALOG = {
    "Beverages": {
        "Fruit Juice": ("Oasis", 30, 140, ["Mango", "Orange", "Mixed Fruit", "Guava", "Apple"]),
        "Sparkling Water": ("Fizz", 25, 90, ["Classic", "Lemon", "Mint", "Berry", "Ginger"]),
        "Energy Drink": ("Volt", 60, 150, ["Classic", "Sugar-Free", "Tropical", "Citrus", "Zero"]),
        "Instant Coffee": ("Aroma", 90, 480, ["Classic", "Premium Blend", "Strong", "Mild", "Decaf"]),
        "Green Tea": ("Leafy", 80, 320, ["Classic", "Tulsi", "Lemon Honey", "Mint", "Jasmine"]),
    },
    "Snacks": {
        "Potato Chips": ("Crunch", 10, 60, ["Sea Salt", "Masala", "Cheese", "Tangy Tomato", "Chilli"]),
        "Whole Grain Biscuits": ("BakeWell", 20, 90, ["Oatmeal", "Honey", "Ragi", "Choco Chip", "Classic"]),
        "Roasted Namkeen": ("DesiSnax", 20, 150, ["Masala", "Moong Dal", "Bhujia", "Mixture", "Peanut"]),
        "Dark Chocolate": ("CocoaPure", 60, 250, ["55% Cocoa", "70% Cocoa", "Almond", "Orange", "Sea Salt"]),
        "Corn Puffs": ("Puffo", 10, 50, ["Cheese Burst", "Masala", "Tomato", "Classic", "Peri Peri"]),
    },
    "Dairy": {
        "Fresh Milk": ("PureDairy", 28, 80, ["Full Cream", "Toned", "Low Fat", "Organic", "A2"]),
        "Probiotic Curd": ("HealthFit", 30, 110, ["Classic", "Low Fat", "Organic", "Greek", "Family Pack"]),
        "Salted Butter": ("GoldChurn", 55, 290, ["Classic", "Garlic", "Low Salt", "Organic", "Family Pack"]),
        "Cheddar Cheese": ("Alpine", 120, 420, ["Classic", "Slices", "Mature", "Smoked", "Cubes"]),
        "Flavoured Yogurt": ("BerryGo", 25, 90, ["Blueberry", "Strawberry", "Mango", "Vanilla", "Peach"]),
    },
    "Personal Care": {
        "Anti-Dandruff Shampoo": ("Glow", 90, 420, ["Aloe Vera", "Charcoal", "Mint", "Tea Tree", "Neem"]),
        "Herbal Soap": ("NaturePure", 30, 120, ["Aloe Vera", "Neem", "Sandal", "Tea Tree", "Turmeric"]),
        "Whitening Toothpaste": ("BrightSmile", 50, 210, ["Mint", "Charcoal", "Clove", "Salt", "Sensitive"]),
        "Moisturizing Lotion": ("SoftSkin", 110, 450, ["Aloe Vera", "Vitamin E", "Cocoa", "Almond", "Rose"]),
        "Face Wash": ("ClearUp", 90, 320, ["Charcoal", "Tea Tree", "Vitamin C", "Neem", "Aloe Vera"]),
    },
    "Home Care": {
        "Liquid Detergent": ("Sparkle", 110, 520, ["Lavender", "Lemon", "Ultra-Strong", "Gentle", "Fresh"]),
        "Anti-Bac Dishwash": ("GermKill", 40, 220, ["Lemon", "Lime", "Ultra-Strong", "Neem", "Orange"]),
        "Pine Floor Cleaner": ("PineFresh", 80, 260, ["Classic", "Lavender", "Lemon", "Ocean", "Neem"]),
        "Toilet Gel": ("DeepClean", 70, 210, ["Ocean Breeze", "Lemon", "Ultra-Strong", "Lavender", "Fresh"]),
        "Glass Cleaner": ("Crystal", 70, 190, ["Streak-Free", "Lemon", "Lavender", "Ocean Breeze", "Refill"]),
    },
}
CATEGORIES = list(CATALOG)
PRODUCT_TYPES = {t: c for c, types in CATALOG.items() for t in types}

# Demand multiplier on each day. Dates move every year, so extend this list annually.
FESTIVALS = {
    date(2025, 10, 19): ("Diwali shopping", 1.5), date(2025, 10, 20): ("Diwali", 1.7),
    date(2025, 12, 24): ("Christmas Eve", 1.3), date(2025, 12, 25): ("Christmas", 1.4),
    date(2025, 12, 31): ("New Year's Eve", 1.5), date(2026, 1, 1): ("New Year's Day", 1.3),
    date(2026, 3, 3): ("Holi shopping", 1.3), date(2026, 3, 4): ("Holi", 1.5),
    date(2026, 8, 15): ("Independence Day", 1.2),
    date(2026, 11, 6): ("Diwali shopping", 1.4), date(2026, 11, 7): ("Diwali shopping", 1.6),
    date(2026, 11, 8): ("Diwali", 1.7),
    date(2026, 12, 24): ("Christmas Eve", 1.3), date(2026, 12, 25): ("Christmas", 1.4),
    date(2026, 12, 31): ("New Year's Eve", 1.5), date(2027, 1, 1): ("New Year's Day", 1.3),
    date(2027, 3, 21): ("Holi shopping", 1.3), date(2027, 3, 22): ("Holi", 1.5),
    date(2027, 8, 15): ("Independence Day", 1.2),
    date(2027, 10, 27): ("Diwali shopping", 1.4), date(2027, 10, 28): ("Diwali shopping", 1.6),
    date(2027, 10, 29): ("Diwali", 1.7),
    date(2027, 12, 24): ("Christmas Eve", 1.3), date(2027, 12, 25): ("Christmas", 1.4),
    date(2027, 12, 31): ("New Year's Eve", 1.5),
}


def festival_name(day: date) -> str | None:
    return FESTIVALS[day][0] if day in FESTIVALS else None


def product_type(name: str) -> str:
    """'Fizz Green Tea - Diet' -> 'Green Tea'."""
    return next((t for t in PRODUCT_TYPES if t in name), "Other")


def starter_products(rng) -> list[dict]:
    """A 125-product range for a brand new database."""
    rows = []
    for category, types in CATALOG.items():
        for kind, (brand, low, high, variants) in types.items():
            for variant in variants:
                price = round(float(rng.uniform(low, high)))
                rows.append({
                    "sku_id": f"SKU{len(rows) + 1:03d}", "category": category,
                    "product_name": f"{brand} {kind} - {variant}", "product_type": kind,
                    "base_price": price,
                    "unit_cost": round(price * float(rng.uniform(0.55, 0.88)), 2),
                })
    return rows
