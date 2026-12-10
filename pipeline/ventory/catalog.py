"""Restaurant master data: perishable ingredients, smart-scale devices, menu and recipes."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Ingredient:
    id: str
    name: str
    category: str  # protein | produce | dairy | seafood | bakery | pantry
    unit: str  # kg | L | pcs
    par_level: float  # target on-hand after the daily 06:00 delivery
    unit_cost: float  # USD per unit
    shelf_life_h: float  # hours from receipt until the lot must be discarded
    scale_id: str  # IoT smart-scale device id
    storage: str  # walk-in | reach-in | dry
    unit_weight_kg: float = 1.0  # kg per unit (pcs -> kg conversion for the scale)


@dataclass(frozen=True)
class MenuItem:
    id: str
    name: str
    category: str  # Burgers | Salads | Sushi | Bowls | Sweets
    price: float
    recipe: dict[str, float] = field(default_factory=dict)  # ingredient_id -> qty per portion
    popularity: float = 1.0  # relative baseline demand weight
    description: str = ""
    image: str = ""

    def cogs(self, ingredients: dict[str, Ingredient]) -> float:
        return round(sum(q * ingredients[i].unit_cost for i, q in self.recipe.items()), 4)

    def margin(self, ingredients: dict[str, Ingredient]) -> float:
        return round(self.price - self.cogs(ingredients), 4)


INGREDIENTS: list[Ingredient] = [
    Ingredient("beef", "Wagyu Beef Mince", "protein", "kg", 17, 22.0, 72, "SCL-WI-01", "walk-in"),
    Ingredient("chicken", "Free-range Chicken Thigh", "protein", "kg", 11, 9.5, 60, "SCL-WI-02", "walk-in"),
    Ingredient("brioche", "Brioche Buns", "bakery", "pcs", 150, 0.6, 46, "SCL-DR-01", "dry", 0.075),
    Ingredient("cheddar", "Aged Cheddar", "dairy", "kg", 4.5, 14.0, 120, "SCL-RI-01", "reach-in"),
    Ingredient("lettuce", "Romaine Lettuce", "produce", "kg", 13, 4.2, 40, "SCL-RI-02", "reach-in"),
    Ingredient("tomato", "Heirloom Tomato", "produce", "kg", 15, 5.5, 44, "SCL-RI-03", "reach-in"),
    Ingredient("avocado", "Hass Avocado", "produce", "kg", 14, 7.8, 30, "SCL-RI-04", "reach-in"),
    Ingredient("greens", "Microgreens Mix", "produce", "kg", 5.2, 18.0, 28, "SCL-RI-05", "reach-in"),
    Ingredient("salmon", "Atlantic Salmon (sashimi)", "seafood", "kg", 18, 32.0, 30, "SCL-WI-03", "walk-in"),
    Ingredient("tuna", "Bluefin Tuna Loin", "seafood", "kg", 8, 48.0, 26, "SCL-WI-04", "walk-in"),
    Ingredient("rice", "Seasoned Sushi Rice", "pantry", "kg", 26, 3.2, 14, "SCL-DR-02", "dry"),
    Ingredient("burrata", "Burrata", "dairy", "kg", 7, 26.0, 40, "SCL-RI-06", "reach-in"),
    Ingredient("milk", "Whole Milk", "dairy", "L", 22, 1.4, 96, "SCL-WI-05", "walk-in"),
    Ingredient("yogurt", "Greek Yogurt", "dairy", "kg", 9, 6.0, 110, "SCL-WI-06", "walk-in"),
]

_IMG = "https://images.unsplash.com/"
MENU: list[MenuItem] = [
    MenuItem("smash_burger", "Classic Smash Burger", "Burgers", 16.0,
             {"beef": 0.18, "brioche": 1, "cheddar": 0.03, "lettuce": 0.02, "tomato": 0.03}, 1.5,
             "Double-smashed wagyu, aged cheddar, house pickles.",
             _IMG + "photo-1568901346375-23c9450c58cd?w=800&q=80"),
    MenuItem("truffle_wagyu", "Truffle Wagyu Burger", "Burgers", 24.0,
             {"beef": 0.22, "brioche": 1, "cheddar": 0.04, "greens": 0.01}, 1.0,
             "Wagyu patty, black truffle aioli, microgreens on brioche.",
             _IMG + "photo-1664232802830-592394491fd2?w=800&q=80"),
    MenuItem("crispy_chicken", "Crispy Chicken Burger", "Burgers", 17.0,
             {"chicken": 0.2, "brioche": 1, "lettuce": 0.03, "tomato": 0.02}, 1.2,
             "Buttermilk thigh, hot honey, crunchy romaine.",
             _IMG + "photo-1606755962773-d324e0a13086?w=800&q=80"),
    MenuItem("caesar", "Grilled Chicken Caesar", "Salads", 15.0,
             {"lettuce": 0.16, "chicken": 0.12, "cheddar": 0.02}, 0.9,
             "Charred romaine, grilled chicken, parmesan crumb.",
             _IMG + "photo-1550304943-4f24f54ddde9?w=800&q=80"),
    MenuItem("avocado_bowl", "Avocado Superfood Bowl", "Salads", 16.0,
             {"avocado": 0.15, "greens": 0.05, "tomato": 0.05}, 0.8,
             "Smashed avocado, microgreens, heirloom tomato, seeds.",
             _IMG + "photo-1646678257368-8c7ae70890ae?w=800&q=80"),
    MenuItem("burrata_caprese", "Burrata Caprese", "Salads", 18.0,
             {"burrata": 0.12, "tomato": 0.15, "greens": 0.02}, 0.7,
             "Creamy burrata, heirloom tomatoes, basil oil.",
             _IMG + "photo-1608897013039-887f21d8c804?w=800&q=80"),
    MenuItem("salmon_nigiri", "Salmon Nigiri (6pc)", "Sushi", 14.0,
             {"salmon": 0.08, "rice": 0.06}, 1.1,
             "Hand-pressed nigiri, aged soy, fresh wasabi.",
             _IMG + "photo-1579584425555-c3ce17fd4351?w=800&q=80"),
    MenuItem("spicy_tuna", "Spicy Tuna Roll", "Sushi", 17.0,
             {"tuna": 0.09, "rice": 0.12, "avocado": 0.03}, 1.0,
             "Bluefin tuna, chili mayo, avocado, tempura crunch.",
             _IMG + "photo-1617196034796-73dfa7b1fd56?w=800&q=80"),
    MenuItem("rainbow_roll", "Rainbow Roll", "Sushi", 21.0,
             {"salmon": 0.05, "tuna": 0.05, "avocado": 0.04, "rice": 0.14}, 0.8,
             "California roll draped in salmon, tuna and avocado.",
             _IMG + "photo-1553621042-f6e147245754?w=800&q=80"),
    MenuItem("poke_bowl", "Salmon Poke Bowl", "Bowls", 19.0,
             {"salmon": 0.14, "rice": 0.2, "avocado": 0.05, "greens": 0.02}, 1.1,
             "Marinated salmon, sushi rice, avocado, ponzu.",
             _IMG + "photo-1546069901-ba9599a7e63c?w=800&q=80"),
    MenuItem("milkshake", "Vanilla Bean Milkshake", "Sweets", 8.0,
             {"milk": 0.35}, 0.9,
             "Thick-spun Madagascar vanilla shake.",
             _IMG + "photo-1572490122747-3968b75cc699?w=800&q=80"),
    MenuItem("parfait", "Greek Yogurt Parfait", "Sweets", 9.0,
             {"yogurt": 0.2, "milk": 0.05}, 0.7,
             "Honeyed yogurt, granola, seasonal berries.",
             _IMG + "photo-1488477181946-6428a0291777?w=800&q=80"),
]

# Location-specific dishes (used by store lineups in stores.py; not on the default menu).
EXTRA_ITEMS: list[MenuItem] = [
    MenuItem("chicken_avo_bowl", "Chicken Avocado Rice Bowl", "Bowls", 15.0,
             {"chicken": 0.15, "rice": 0.18, "avocado": 0.05, "greens": 0.02}, 1.2,
             "Grab-and-go lunch bowl: grilled thigh, sushi rice, avocado.",
             _IMG + "photo-1759429179911-4e1f0e4e69f7?w=800&q=80"),
    MenuItem("salmon_hand_roll", "Salmon Avocado Hand Roll", "Sushi", 9.0,
             {"salmon": 0.05, "rice": 0.08, "avocado": 0.03}, 1.2,
             "Crisp nori cone, salmon, avocado - eat it at the gate.",
             _IMG + "photo-1791386809517-60f40f5372dd?w=800&q=80"),
    MenuItem("kids_slider", "Kids Cheeseburger Sliders", "Burgers", 11.0,
             {"beef": 0.1, "brioche": 2, "cheddar": 0.03}, 1.0,
             "Two mini wagyu sliders with cheddar, served with fruit.",
             _IMG + "photo-1764471443859-a997da49b4d0?w=800&q=80"),
    MenuItem("family_platter", "Family Sushi Platter (24pc)", "Sushi", 56.0,
             {"salmon": 0.2, "tuna": 0.14, "rice": 0.42, "avocado": 0.06}, 0.45,
             "Nigiri, rolls and sashimi to share - feeds four.",
             _IMG + "photo-1611143669185-af224c5e3252?w=800&q=80"),
    MenuItem("iced_latte", "Iced Vanilla Latte", "Sweets", 6.5,
             {"milk": 0.3}, 1.3,
             "Double shot over ice with whole milk and vanilla bean.",
             _IMG + "photo-1517701550927-30cf4ba1dba5?w=800&q=80"),
]
ALL_ITEMS: list[MenuItem] = MENU + EXTRA_ITEMS

INGREDIENT_BY_ID: dict[str, Ingredient] = {i.id: i for i in INGREDIENTS}
MENU_BY_ID: dict[str, MenuItem] = {m.id: m for m in ALL_ITEMS}
INGREDIENT_IDS: list[str] = [i.id for i in INGREDIENTS]
STORAGE_TEMP_C: dict[str, float] = {"walk-in": 2.8, "reach-in": 3.6, "dry": 20.5}


def recipe_rows() -> list[dict]:
    """Flattened recipe bill-of-materials (also exported as a dbt seed)."""
    return [{"item_id": m.id, "ingredient_id": i, "qty_per_portion": float(q)} for m in ALL_ITEMS for i, q in m.recipe.items()]
