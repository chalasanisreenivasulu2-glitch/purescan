
import json
import os
import time
import urllib.parse
import urllib.request
from typing import Any

OFF_SEARCH_URL = "https://world.openfoodfacts.org/api/v2/search"
USER_AGENT = os.getenv(
    "OFF_USER_AGENT",
    "HealthScannerSeeder/1.0 (srinivas@example.com)",
)

ALLOWED_DOMAINS = {"FOOD", "COSMETIC"}
ALLOWED_RATING_BANDS = {"EXCELLENT", "GOOD", "POOR", "BAD"}

FOOD_DOMAIN = os.getenv("SEED_DOMAIN", "FOOD").strip().upper()
if FOOD_DOMAIN not in ALLOWED_DOMAINS:
    FOOD_DOMAIN = "FOOD"

COSMETIC_DOMAIN = os.getenv("SEED_COSMETIC_DOMAIN", "COSMETIC").strip().upper()
if COSMETIC_DOMAIN not in ALLOWED_DOMAINS:
    COSMETIC_DOMAIN = "COSMETIC"

ALLOW_OFF_RATING_BAND = os.getenv("SEED_USE_OFF_RATING_BAND", "0").strip() in {"1", "true", "TRUE"}
DEFAULT_RATING_BAND = os.getenv("SEED_DEFAULT_RATING_BAND", "").strip().upper() or None
if DEFAULT_RATING_BAND not in ALLOWED_RATING_BANDS:
    DEFAULT_RATING_BAND = None

NUTRISCORE_TO_BAND = {
    "A": "EXCELLENT",
    "B": "GOOD",
    "C": "POOR",
    "D": "BAD",
    "E": "BAD",
}

FALLBACK_ITEMS: list[dict[str, Any]] = [
    {
        "barcode": "8901725121011",
        "name": "Maggi 2-Minute Masala Noodles",
        "brand": "Nestle India",
        "domain": "FOOD",
        "rating_band": "BAD",
        "health_score": 28,
        "is_organic": False,
        "nutrition": {
            "energy_kcal": 428.0,
            "sugars_g": 2.1,
            "saturated_fat_g": 6.4,
            "sodium_mg": 1150.0,
            "fiber_g": 2.3,
            "protein_g": 8.4,
            "fruits_veg_nuts_pct": 5.0,
        },
    },
    {
        "barcode": "8901063011015",
        "name": "Britannia Good Day Butter Cookies",
        "brand": "Britannia",
        "domain": "FOOD",
        "rating_band": "BAD",
        "health_score": 24,
        "is_organic": False,
        "nutrition": {
            "energy_kcal": 502.0,
            "sugars_g": 24.5,
            "saturated_fat_g": 11.2,
            "sodium_mg": 310.0,
            "fiber_g": 1.8,
            "protein_g": 6.5,
            "fruits_veg_nuts_pct": 0.0,
        },
    },
    {
        "barcode": "8904004400112",
        "name": "Haldiram's Nagpur Aloo Bhujia",
        "brand": "Haldiram's",
        "domain": "FOOD",
        "rating_band": "POOR",
        "health_score": 41,
        "is_organic": False,
        "nutrition": {
            "energy_kcal": 578.0,
            "sugars_g": 1.2,
            "saturated_fat_g": 14.8,
            "sodium_mg": 920.0,
            "fiber_g": 5.4,
            "protein_g": 11.6,
            "fruits_veg_nuts_pct": 25.0,
        },
    },
    {
        "barcode": "8901262150108",
        "name": "Amul Taaza Toned Milk",
        "brand": "Amul",
        "domain": "FOOD",
        "rating_band": "GOOD",
        "health_score": 78,
        "is_organic": False,
        "nutrition": {
            "energy_kcal": 58.0,
            "sugars_g": 4.7,
            "saturated_fat_g": 1.9,
            "sodium_mg": 50.0,
            "fiber_g": 0.0,
            "protein_g": 3.1,
            "fruits_veg_nuts_pct": 0.0,
        },
    },
    {
        "barcode": "8901030865123",
        "name": "Colgate Strong Teeth Anticavity Toothpaste",
        "brand": "Colgate",
        "domain": "COSMETIC",
        "rating_band": None,
        "health_score": None,
        "is_organic": False,
        "nutrition": None,
    },
    {
        "barcode": "8901157001234",
        "name": "Dove Cream Beauty Bathing Bar",
        "brand": "Dove",
        "domain": "COSMETIC",
        "rating_band": None,
        "health_score": None,
        "is_organic": False,
        "nutrition": None,
    },
]


def sql_literal(val: Any) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "TRUE" if val else "FALSE"
    if isinstance(val, (int, float)):
        return str(val)
    escaped = str(val).replace("'", "''")
    return f"'{escaped}'"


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


def extract_sodium_mg(nutriments: dict[str, Any]) -> float | None:
    sodium_val = to_float(nutriments.get("sodium_100g"))
    if sodium_val is not None:
        return round(sodium_val if sodium_val > 5000 else sodium_val * 1000.0, 2)
    salt_g = to_float(nutriments.get("salt_100g"))
    if salt_g is not None:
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


def resolve_rating_band(raw_grade: str | None) -> str | None:
    if not ALLOW_OFF_RATING_BAND:
        return DEFAULT_RATING_BAND
    grade = (raw_grade or "").strip().upper()
    return NUTRISCORE_TO_BAND.get(grade, DEFAULT_RATING_BAND)


def fetch_off_india(pages: int = 1, page_size: int = 25) -> list[dict[str, Any]]:
    if pages <= 0:
        return []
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
    items: list[dict[str, Any]] = []
    for page in range(1, pages + 1):
        qs = urllib.parse.urlencode(
            {
                "countries_tags": "en:india",
                "fields": fields,
                "page": page,
                "page_size": page_size,
                "sort_by": "unique_scans_n",
            }
        )
        req = urllib.request.Request(
            f"{OFF_SEARCH_URL}?{qs}",
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            print(f"Warning: OFF page {page} skipped ({exc})")
            break

        batch = payload.get("products") or []
        if not batch:
            break
        items.extend(batch)
        time.sleep(6.5)
    return items


def build_sql() -> str:
    by_barcode: dict[str, tuple[dict[str, Any], dict[str, Any] | None]] = {}

    for row in FALLBACK_ITEMS:
        bc = row["barcode"]
        domain = row["domain"] if row["domain"] in ALLOWED_DOMAINS else FOOD_DOMAIN
        band = row["rating_band"] if row["rating_band"] in ALLOWED_RATING_BANDS else None
        score = row["health_score"]
        if score is not None and not (0 <= score <= 100):
            score = None

        nutr_payload = row["nutrition"]
        nutr_row = {"barcode": bc, **nutr_payload} if nutr_payload is not None else None

        by_barcode[bc] = (
            {
                "barcode": bc,
                "name": row["name"],
                "brand": row["brand"],
                "domain": domain,
                "is_organic": row["is_organic"],
                "image_url": None,
                "health_score": score,
                "rating_band": band,
                "score_breakdown": '{"source":"curated_india_fallback"}',
                "verification_status": "VERIFIED",
            },
            nutr_row,
        )

    pages = int(os.getenv("OFF_PAGES", "1"))
    page_size = int(os.getenv("OFF_PAGE_SIZE", "25"))
    for raw in fetch_off_india(pages=pages, page_size=page_size):
        bc = str(raw.get("code") or "").strip()
        name = str(raw.get("product_name_en") or raw.get("product_name") or "").strip()
        if not bc.isdigit() or not name:
            continue
        brands = str(raw.get("brands") or "").strip()
        brand = brands.split(",")[0].strip()[:120] if brands else None
        labels = raw.get("labels_tags") or []
        is_organic = any("organic" in str(t).lower() for t in labels)
        image_url = str(raw.get("image_front_url") or "").strip() or None

        nutr = raw.get("nutriments") or {}
        energy_kcal = extract_energy_kcal(nutr)
        sugars_g = to_float(nutr.get("sugars_100g"))
        sat_fat_g = to_float(nutr.get("saturated-fat_100g"))
        sodium_mg = extract_sodium_mg(nutr)
        fiber_g = to_float(nutr.get("fiber_100g"))
        protein_g = to_float(nutr.get("proteins_100g"))
        fv_pct = to_float(
            nutr.get("fruits-vegetables-nuts-estimate-from-ingredients_100g")
            or nutr.get("fruits-vegetables-nuts_100g")
        )
        if fv_pct is not None:
            fv_pct = max(0.0, min(100.0, fv_pct))

        has_nutrition = any(
            v is not None
            for v in (energy_kcal, sugars_g, sat_fat_g, sodium_mg, fiber_g, protein_g, fv_pct)
        )
        by_barcode[bc] = (
            {
                "barcode": bc,
                "name": name[:255],
                "brand": brand,
                "domain": FOOD_DOMAIN,
                "is_organic": is_organic,
                "image_url": image_url,
                "health_score": None,
                "rating_band": resolve_rating_band(raw.get("nutriscore_grade")),
                "score_breakdown": '{"source":"openfoodfacts_india"}',
                "verification_status": "VERIFIED",
            },
            (
                {
                    "barcode": bc,
                    "energy_kcal": energy_kcal,
                    "sugars_g": sugars_g,
                    "saturated_fat_g": sat_fat_g,
                    "sodium_mg": sodium_mg,
                    "fiber_g": fiber_g,
                    "protein_g": protein_g,
                    "fruits_veg_nuts_pct": fv_pct,
                }
                if has_nutrition
                else None
            ),
        )

    lines = ["BEGIN;"]
    for prod, nutr in by_barcode.values():
        lines.append(
            "INSERT INTO public.products "
            "(barcode, name, brand, domain, category_id, is_organic, image_url, health_score, rating_band, score_breakdown, verification_status) "
            f"VALUES ({sql_literal(prod['barcode'])}, {sql_literal(prod['name'])}, {sql_literal(prod['brand'])}, "
            f"{sql_literal(prod['domain'])}, NULL, {sql_literal(prod['is_organic'])}, {sql_literal(prod['image_url'])}, "
            f"{sql_literal(prod['health_score'])}, {sql_literal(prod['rating_band'])}, {sql_literal(prod['score_breakdown'])}::jsonb, {sql_literal(prod['verification_status'])}) "
            "ON CONFLICT (barcode) DO UPDATE SET "
            "name = EXCLUDED.name, "
            "brand = COALESCE(EXCLUDED.brand, public.products.brand), "
            "domain = EXCLUDED.domain, "
            "is_organic = EXCLUDED.is_organic, "
            "image_url = COALESCE(EXCLUDED.image_url, public.products.image_url), "
            "health_score = COALESCE(EXCLUDED.health_score, public.products.health_score), "
            "rating_band = COALESCE(EXCLUDED.rating_band, public.products.rating_band), "
            "score_breakdown = EXCLUDED.score_breakdown, "
            "verification_status = EXCLUDED.verification_status, "
            "updated_at = NOW();"
        )
        if nutr is not None:
            nutr_barcode = nutr.get("barcode") or prod["barcode"]
            lines.append(
                "INSERT INTO public.food_nutrition_profiles "
                "(barcode, energy_kcal, sugars_g, saturated_fat_g, sodium_mg, fiber_g, protein_g, fruits_veg_nuts_pct) "
                f"VALUES ({sql_literal(nutr_barcode)}, {sql_literal(nutr['energy_kcal'])}, {sql_literal(nutr['sugars_g'])}, "
                f"{sql_literal(nutr['saturated_fat_g'])}, {sql_literal(nutr['sodium_mg'])}, {sql_literal(nutr['fiber_g'])}, "
                f"{sql_literal(nutr['protein_g'])}, {sql_literal(nutr['fruits_veg_nuts_pct'])}) "
                "ON CONFLICT (barcode) DO UPDATE SET "
                "energy_kcal = COALESCE(EXCLUDED.energy_kcal, public.food_nutrition_profiles.energy_kcal), "
                "sugars_g = COALESCE(EXCLUDED.sugars_g, public.food_nutrition_profiles.sugars_g), "
                "saturated_fat_g = COALESCE(EXCLUDED.saturated_fat_g, public.food_nutrition_profiles.saturated_fat_g), "
                "sodium_mg = COALESCE(EXCLUDED.sodium_mg, public.food_nutrition_profiles.sodium_mg), "
                "fiber_g = COALESCE(EXCLUDED.fiber_g, public.food_nutrition_profiles.fiber_g), "
                "protein_g = COALESCE(EXCLUDED.protein_g, public.food_nutrition_profiles.protein_g), "
                "fruits_veg_nuts_pct = COALESCE(EXCLUDED.fruits_veg_nuts_pct, public.food_nutrition_profiles.fruits_veg_nuts_pct);"
            )
    lines.append("COMMIT;")
    return "\n".join(lines) + "\n"


def main() -> None:
    sql = build_sql()
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "seed_india_products.sql")
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(sql)
    print(f"Wrote {out_path} ({len(sql.splitlines())} lines).")


if __name__ == "__main__":
    main()
