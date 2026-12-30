"""The simulated shop: who comes in, what they buy, and what that does to stock.

Everything here is made up, but it has the patterns a real shop has: rush hours,
weekends, festivals, bestsellers, weekly promotions, products bought together,
the odd unusual day, and a shopkeeper who sometimes runs out.
"""
import hashlib
from collections import defaultdict
from datetime import date, datetime, timedelta

import numpy as np

from catalog import FESTIVALS
from config import ORDERS_PER_DAY, TZ

# Relative number of customers in each hour, midnight to 11 pm.
HOUR_WEIGHTS = np.array([.25, .15, .15, .15, .2, .5, 1.6, 3.2, 3.8, 2.8, 2.2, 2.2,
                         2.6, 2.3, 1.8, 1.9, 2.6, 3.8, 5.0, 5.4, 4.6, 3.0, 1.5, .6])
WEEKDAY = [0.92, 0.92, 0.95, 0.98, 1.08, 1.30, 1.25]  # Monday first
CATEGORY_WEIGHT = {"Dairy": 1.5, "Snacks": 1.35, "Beverages": 1.2,
                   "Personal Care": .5, "Home Care": .45}
# Extra pull of a category by part of day: morning, midday, evening, night.
DAYPART = {"Dairy": (2.0, .8, .8, .5), "Snacks": (.6, 1.0, 1.5, 1.6),
           "Beverages": (1.1, 1.2, 1.0, 1.3), "Personal Care": (.6, 1.1, 1.1, .8),
           "Home Care": (.6, 1.3, 1.0, .4)}
# If the first type is in the basket, the second is likely to join it.
PAIRS = {
    "Potato Chips": ["Sparkling Water", "Energy Drink"], "Roasted Namkeen": ["Fruit Juice"],
    "Whole Grain Biscuits": ["Green Tea", "Fresh Milk"], "Instant Coffee": ["Fresh Milk"],
    "Green Tea": ["Whole Grain Biscuits"], "Fresh Milk": ["Probiotic Curd"],
    "Cheddar Cheese": ["Salted Butter"], "Herbal Soap": ["Anti-Dandruff Shampoo"],
    "Whitening Toothpaste": ["Herbal Soap"], "Liquid Detergent": ["Anti-Bac Dishwash"],
    "Pine Floor Cleaner": ["Toilet Gel"], "Dark Chocolate": ["Flavoured Yogurt"],
}
UNITS_PER_ORDER = 2.6  # approximate; only used to size the opening stock


def stable(*key) -> float:
    """A number in [0, 1) that is always the same for the same key."""
    digest = hashlib.md5("|".join(map(str, key)).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


def day_factor(day: date) -> float:
    factor = WEEKDAY[day.weekday()] * FESTIVALS.get(day, ("", 1.0))[1]
    if day.day <= 5:
        factor *= 1.08  # just after payday
    return factor * (0.94 + 0.12 * stable("day", day))


def category_shock(day: date, category: str) -> float:
    """About 1 day in 60, one category has an unusual day."""
    roll = stable("shock", day, category)
    return 2.3 if roll < 0.010 else 0.35 if roll < 0.017 else 1.0


def orders_per_hour(when: datetime) -> float:
    share = HOUR_WEIGHTS[when.hour] / HOUR_WEIGHTS.sum()
    return ORDERS_PER_DAY * share * day_factor(when.date())


def promo_percent(sku_id: str, day: date) -> int:
    """Each week about 8% of products are discounted."""
    year, week, _ = day.isocalendar()
    if stable("promo", sku_id, year, week) >= 0.08:
        return 0
    return (10, 15, 20)[int(stable("depth", sku_id, year, week) * 3)]


class Shop:
    def __init__(self, products: list[dict], stock: dict[str, dict], rng=None):
        self.products = products
        self.rng = rng or np.random.default_rng()
        ranks = np.argsort(np.argsort([stable("rank", p["sku_id"]) for p in products]))
        self.popularity = np.array([
            CATEGORY_WEIGHT.get(p["category"], 1.0) / (rank + 6) ** 0.8
            for p, rank in zip(products, ranks)
        ])
        self.by_type = defaultdict(list)
        for i, p in enumerate(products):
            self.by_type[p["product_type"]].append(i)
        self._weights = {}
        self.stock = stock
        for p, share in zip(products, self.popularity / self.popularity.sum()):
            if p["sku_id"] not in stock:
                stock[p["sku_id"]] = self._opening_stock(p["sku_id"], share)

    def _opening_stock(self, sku_id: str, share: float) -> dict:
        daily = share * ORDERS_PER_DAY * UNITS_PER_ORDER
        lead = 1 + int(stable("lead", sku_id) * 4)
        # The shopkeeper reorders on a fixed gut-feel level that ignores real demand.
        guess = 0.7 + stable("guess", sku_id) * 1.1
        reorder_point = max(3, round(daily * lead * guess))
        order_up_to = reorder_point + max(8, round(daily * 8))
        return {"on_hand": order_up_to, "reorder_point": reorder_point,
                "order_up_to": order_up_to, "lead_time_days": lead, "on_order": 0, "eta": None}

    def _day_weights(self, when: datetime):
        part = 0 if 5 <= when.hour < 11 else 1 if 11 <= when.hour < 16 else \
            2 if 16 <= when.hour < 21 else 3
        key = (when.date(), part)
        if key not in self._weights:
            if len(self._weights) > 16:
                self._weights.clear()
            self._weights[key] = np.array([
                pop * DAYPART.get(p["category"], (1, 1, 1, 1))[part]
                * category_shock(when.date(), p["category"])
                * (1 + promo_percent(p["sku_id"], when.date()) * 0.04)
                for p, pop in zip(self.products, self.popularity)
            ])
        return self._weights[key]

    def _pick(self, weights, candidates=None) -> int:
        pool = weights if candidates is None else weights[candidates]
        totals = np.cumsum(pool)
        at = min(int(np.searchsorted(totals, self.rng.random() * totals[-1], "right")),
                 len(totals) - 1)
        return at if candidates is None else candidates[at]

    def _choose_basket(self, when: datetime) -> list[int]:
        weights = self._day_weights(when)
        size = min(1 + self.rng.poisson(0.9), 6, len(self.products))
        basket = [self._pick(weights)]
        for _ in range(size - 1):
            partners = PAIRS.get(self.products[basket[-1]]["product_type"], [])
            options = [i for t in partners for i in self.by_type.get(t, [])]
            use_pair = options and self.rng.random() < 0.45
            item = self._pick(weights, options if use_pair else None)
            if item not in basket:
                basket.append(item)
        return basket

    def serve_customer(self, when: datetime) -> list[dict]:
        """One customer's order as a list of lines. Empty if nothing was in stock."""
        lines = []
        for i in self._choose_basket(when):
            p = self.products[i]
            item = self.stock[p["sku_id"]]
            if item["eta"] and item["eta"] <= when:
                item.update(on_hand=item["on_hand"] + item["on_order"], on_order=0, eta=None)
            wanted = int(self.rng.choice([1, 2, 3], p=[.78, .17, .05]))
            units = min(wanted, item["on_hand"])
            if units:
                percent = promo_percent(p["sku_id"], when.date())
                price = round(float(p["base_price"]) * (1 - percent / 100), 2)
                item["on_hand"] -= units
                lines.append({
                    "sales_date": when, "sku_id": p["sku_id"], "store_id": "STORE_MAIN",
                    "units_sold": units, "unit_price": price,
                    "total_price": round(price * units, 2), "discount": percent,
                    "channel": "Retail", "unit_cost": float(p["unit_cost"]),
                })
            if item["on_hand"] <= item["reorder_point"] and not item["on_order"]:
                late = 2 if self.rng.random() < 0.1 else 0
                item["on_order"] = item["order_up_to"] - item["on_hand"]
                item["eta"] = when + timedelta(
                    days=item["lead_time_days"] + late, hours=float(self.rng.uniform(-6, 6)))
        return lines

    def arrivals(self, start: datetime, end: datetime):
        """Customer arrival times between two moments, in order."""
        hour = start.astimezone(TZ).replace(minute=0, second=0, microsecond=0)
        while hour < end:
            count = self.rng.poisson(orders_per_hour(hour))
            for offset in np.sort(self.rng.uniform(0, 3600, count)):
                when = hour + timedelta(seconds=float(offset))
                if start < when < end:
                    yield when
            hour += timedelta(hours=1)

    def seconds_to_next(self, now: datetime) -> float:
        gap = self.rng.exponential(3600 / orders_per_hour(now.astimezone(TZ)))
        return float(np.clip(gap, 4, 300))
