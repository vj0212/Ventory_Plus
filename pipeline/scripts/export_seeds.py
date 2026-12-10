"""Export catalog master data as dbt seeds (menu_items, ingredients, recipes)."""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ventory.catalog import ALL_ITEMS as MENU, INGREDIENTS, recipe_rows  # noqa: E402

SEEDS = ROOT / "dbt" / "ventory_dbt" / "seeds"


def write(name: str, rows: list[dict]) -> None:
    with open(SEEDS / f"{name}.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    SEEDS.mkdir(parents=True, exist_ok=True)
    write("menu_items", [{"item_id": m.id, "item_name": m.name, "category": m.category, "price": m.price,
                          "popularity": m.popularity} for m in MENU])
    write("ingredients", [{"ingredient_id": i.id, "ingredient_name": i.name, "category": i.category, "unit": i.unit,
                           "par_level": i.par_level, "unit_cost": i.unit_cost, "shelf_life_h": i.shelf_life_h,
                           "scale_id": i.scale_id, "storage": i.storage} for i in INGREDIENTS])
    write("recipes", recipe_rows())
    print(f"seeds written to {SEEDS}")
