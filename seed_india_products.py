import os
import time
from typing import Any

import psycopg
import requests

OFF_SEARCH_URL = "https://world.openfoodfacts.org/api/v2/search"
USER_AGENT = os.getenv(
    "OFF_USER_AGENT",
    "HealthScannerSeeder/1.0 (contact@example.com)",
)

DEFAULT_DATABASE_URL = (
    "postgresql://scanner_user:scanner_password@localhost:5432/health_scanner"
)


def to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        num = float(val)
        if num != num or num in (float("inf"), float("-inf")):
            return None
        return round(num, 4)
    except (TypeError, ValueError):
        return None


def to_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(round(float(val)))
    except (TypeError, ValueError):
        return None


def extract_sodium_mg(nutriments: dict[str, Any]) -> float | None:
    # Prefer explicit sodium_100g (often in g or mg depending on source; OFF is typically g)
    sodium_g = to_float(nutriments.get("sodium_100g"))
    if sodium_g is not None:
        # Sanity guard: if already > 5000, treat as mg; otherwise convert g -> mg
        return round(sodium_g if sodium_g > 5000 else sodium_g * 1000.0, 2)

    salt_g = to_float(nutriments.get("salt_100g"))
    if salt_g is not None:
        # Table salt (NaCl) is ~39.3% sodium by mass
        return round(salt_g * 393.4, 2)

    return None


def extract_energy_kcal(nutriments: dict[str, Any]) -> float | None:
    kcal = to_float(nutriments.get("energy-kcal_100g"))
    if kcal is not None:
        return kcal

    kj = to_float(nutriments.get("energy-kj_100g"))
    if kj is not None:
        return round(kj / 4.184, 2)

    return None


def extract_fv_pct(nutriments: dict[str, Any]) -> float | None:
    for key in (
        "fruits-vegetables-nuts-estimate-from-ingredients_100g",
        "fruits-vegetables-nuts_100g",
    ):
        val = to_float(nutriments.get(key))
        if val is not None:
            return max(0.0, min(100.0, val))
    return None


def fetch_india_products(pages: int = 3, page_size: int = 50) -> list[dict[str, Any]]:
    headers = {"User-Agent": USER_AGENT}
    products: list[dict[str, Any]] = []
    fields = ",".join(
        [
            "code",
            "product_name",
            "product_name_en",
            "brands",
            "image_front_url",
            "labels_tags",
            "nutriscore_grade",
            "nutriments",
        ]
    )

    for page in range(1, pages + 1):
        params = {
            "countries_tags": "en:india",
            "fields": fields,
            "page": page,
            "page_size": page_size,
            "sort_by": "unique_scans_n",
        }
        resp = requests.get(OFF_SEARCH_URL, params=params, headers=headers, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        batch = data.get("products") or []
        if not batch:
            break
        products.extend(batch)
        # Respect Open Food Facts search rate limits (~10 req/min)
        time.sleep(6.5)

    return products


def normalize_record(raw: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None] | None:
    barcode = str(raw.get("code") or "").strip()
    if not barcode or not barcode.isdigit():
        return None

    name = (
        str(raw.get("product_name_en") or raw.get("product_name") or "").strip()
    )
    if not name:
        return None

    brands_raw = str(raw.get("brands") or "").strip()
    brand = brands_raw.split(",")[0].strip() if brands_raw else None

    labels = raw.get("labels_tags") or []
    is_organic = any("organic" in str(tag).lower() for tag in labels)

    image_url = str(raw.get("image_front_url") or "").strip() or None

    grade = str(raw.get("nutriscore_grade") or "").strip().upper()
    rating_band = grade if grade in {"A", "B", "C", "D", "E"} else None

    nutriments = raw.get("nutriments") or {}
    energy_kcal = extract_energy_kcal(nutriments)
    sugars_g = to_float(nutriments.get("sugars_100g"))
    saturated_fat_g = to_float(nutriments.get("saturated-fat_100g"))
    sodium_mg = extract_sodium_mg(nutriments)
    fiber_g = to_float(nutriments.get("fiber_100g"))
    protein_g = to_float(nutriments.get("proteins_100g"))
    fv_pct = extract_fv_pct(nutriments)

    product_row = {
        "barcode": barcode,
        "name": name[:255],
        "brand": brand[:120] if brand else None,
        "domain": "food",
        "category_id": None,
        "is_organic": is_organic,
        "image_url": image_url,
        "health_score": None,
        "rating_band": rating_band,
        "score_breakdown": '{"source":"openfoodfacts_india"}',
        "verification_status": "VERIFIED",
    }

    has_any_nutrition = any(
        v is not None
        for v in (
            energy_kcal,
            sugars_g,
            saturated_fat_g,
            sodium_mg,
            fiber_g,
            protein_g,
            fv_pct,
        )
    )

    nutrition_row = (
        {
            "barcode": barcode,
            "energy_kcal": energy_kcal,
            "sugars_g": sugars_g,
            "saturated_fat_g": saturated_fat_g,
            "sodium_mg": sodium_mg,
            "fiber_g": fiber_g,
            "protein_g": protein_g,
            "fruits_veg_nuts_pct": fv_pct,
        }
        if has_any_nutrition
        else None
    )

    return product_row, nutrition_row


UPSERT_PRODUCT_SQL = """
INSERT INTO public.products (
    barcode, name, brand, domain, category_id, is_organic,
    image_url, health_score, rating_band, score_breakdown, verification_status
)
VALUES (
    %(barcode)s, %(name)s, %(brand)s, %(domain)s, %(category_id)s, %(is_organic)s,
    %(image_url)s, %(health_score)s, %(rating_band)s, %(score_breakdown)s::jsonb, %(verification_status)s
)
ON CONFLICT (barcode) DO UPDATE SET
    name = EXCLUDED.name,
    brand = COALESCE(EXCLUDED.brand, public.products.brand),
    domain = EXCLUDED.domain,
    is_organic = EXCLUDED.is_organic,
    image_url = COALESCE(EXCLUDED.image_url, public.products.image_url),
    rating_band = COALESCE(EXCLUDED.rating_band, public.products.rating_band),
    score_breakdown = EXCLUDED.score_breakdown,
    verification_status = EXCLUDED.verification_status,
    updated_at = NOW();
"""

UPSERT_NUTRITION_SQL = """
INSERT INTO public.food_nutrition_profiles (
    barcode, energy_kcal, sugars_g, saturated_fat_g,
    sodium_mg, fiber_g, protein_g, fruits_veg_nuts_pct
)
VALUES (
    %(barcode)s, %(energy_kcal)s, %(sugars_g)s, %(saturated_fat_g)s,
    %(sodium_mg)s, %(fiber_g)s, %(protein_g)s, %(fruits_veg_nuts_pct)s
)
ON CONFLICT (barcode) DO UPDATE SET
    energy_kcal = COALESCE(EXCLUDED.energy_kcal, public.food_nutrition_profiles.energy_kcal),
    sugars_g = COALESCE(EXCLUDED.sugars_g, public.food_nutrition_profiles.sugars_g),
    saturated_fat_g = COALESCE(EXCLUDED.saturated_fat_g, public.food_nutrition_profiles.saturated_fat_g),
    sodium_mg = COALESCE(EXCLUDED.sodium_mg, public.food_nutrition_profiles.sodium_mg),
    fiber_g = COALESCE(EXCLUDED.fiber_g, public.food_nutrition_profiles.fiber_g),
    protein_g = COALESCE(EXCLUDED.protein_g, public.food_nutrition_profiles.protein_g),
    fruits_veg_nuts_pct = COALESCE(EXCLUDED.fruits_veg_nuts_pct, public.food_nutrition_profiles.fruits_veg_nuts_pct);
"""


def main() -> None:
    dsn = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
    pages = int(os.getenv("OFF_PAGES", "2"))
    page_size = int(os.getenv("OFF_PAGE_SIZE", "50"))

    raw_items = fetch_india_products(pages=pages, page_size=page_size)
    print(f"Fetched {len(raw_items)} raw items from Open Food Facts (en:india).")

    products_upserted = 0
    nutrition_upserted = 0
    skipped = 0

    with psycopg.connect(dsn, autocommit=False) as conn:
        with conn.cursor() as cur:
            for raw in raw_items:
                normalized = normalize_record(raw)
                if not normalized:
                    skipped += 1
                    continue
                product_row, nutrition_row = normalized
                cur.execute(UPSERT_PRODUCT_SQL, product_row)
                products_upserted += 1

                if nutrition_row is not None:
                    cur.execute(UPSERT_NUTRITION_SQL, nutrition_row)
                    nutrition_upserted += 1

        conn.commit()

    print(
        f"Done. Upserted products={products_upserted}, "
        f"nutrition_profiles={nutrition_upserted}, skipped={skipped}."
    )


if __name__ == "__main__":
    main()