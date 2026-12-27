from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx
import psycopg

DEFAULT_DB_URL = "postgresql://scanner_user:scanner_password@localhost:5432/health_scanner"
SAMPLE_BARCODES = [
    "3017620422003",  # Nutella
    "5449000000996",  # Coca-Cola Original
    "7622210449283",  # Oreo
    "8000500310427",  # Kinder Bueno
    "3274080005003",  # Cristaline Spring Water
]


def score_nutriments(nutriments: dict[str, Any]) -> tuple[int, str, dict[str, Any]]:
    sugar = float(nutriments.get("sugars_100g") or 0.0)
    sat_fat = float(nutriments.get("saturated-fat_100g") or 0.0)
    salt = float(nutriments.get("salt_100g") or 0.0)
    fiber = float(nutriments.get("fiber_100g") or 0.0)
    protein = float(nutriments.get("proteins_100g") or 0.0)

    score = 80
    score -= min(35, int(sugar * 0.8))
    score -= min(25, int(sat_fat * 2.0))
    score -= min(20, int(salt * 8.0))
    score += min(10, int(fiber * 1.5))
    score += min(10, int(protein * 0.6))
    score = max(0, min(100, score))

    if score >= 75:
        band = "EXCELLENT"
    elif score >= 55:
        band = "GOOD"
    elif score >= 35:
        band = "POOR"
    else:
        band = "BAD"

    breakdown = {
        "sugars_100g": sugar,
        "saturated_fat_100g": sat_fat,
        "salt_100g": salt,
        "fiber_100g": fiber,
        "proteins_100g": protein,
    }
    return score, band, breakdown


def extract_category(prod: dict[str, Any]) -> tuple[str | None, str | None]:
    tags = prod.get("categories_tags") or []
    for raw_tag in tags:
        tag = str(raw_tag).strip()
        if tag.startswith("en:"):
            clean = tag.removeprefix("en:").replace("-", " ").strip()
            slug = re.sub(r"[^a-z0-9]+", "-", clean.lower()).strip("-")
            if clean and slug:
                return clean.title()[:120], slug[:120]

    raw_cats = (prod.get("categories") or "").split(",")
    for part in raw_cats:
        clean = part.strip()
        if clean:
            slug = re.sub(r"[^a-z0-9]+", "-", clean.lower()).strip("-")
            if slug:
                return clean[:120], slug[:120]

    return None, None


def fetch_product(client: httpx.Client, barcode: str) -> dict[str, Any] | None:
    url = f"https://world.openfoodfacts.org/api/v2/product/{barcode}.json"
    resp = client.get(url, timeout=15.0)
    if resp.status_code != 200:
        return None
    data = resp.json()
    if data.get("status") != 1 or not isinstance(data.get("product"), dict):
        return None
    return data["product"]


def upsert_category(conn: psycopg.Connection[Any], cat_name: str | None, slug: str | None) -> int | None:
    if not cat_name:
        return None

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT category_id
            FROM categories
            WHERE LOWER(slug) = LOWER(%(slug)s) OR LOWER(name) = LOWER(%(name)s)
            LIMIT 1;
            """,
            {"slug": slug, "name": cat_name},
        )
        existing = cur.fetchone()
        if existing:
            return int(existing[0])

        cur.execute(
            """
            INSERT INTO categories (domain, slug, name)
            VALUES ('FOOD', %(slug)s, %(name)s)
            RETURNING category_id;
            """,
            {"slug": slug, "name": cat_name},
        )
        row = cur.fetchone()
        return int(row[0]) if row else None


def upsert_product(
    conn: psycopg.Connection[Any],
    barcode: str,
    prod: dict[str, Any],
    category_id: int | None,
) -> bool:
    name = (prod.get("product_name") or prod.get("product_name_en") or "").strip()[:255]
    if not name:
        return False

    brand_raw = (prod.get("brands") or "").split(",")[0].strip()
    brand = brand_raw[:150] if brand_raw else None
    image_url = (prod.get("image_front_url") or prod.get("image_url") or "").strip() or None

    labels_tags = prod.get("labels_tags") or []
    is_organic = any("organic" in str(tag).lower() or "bio" in str(tag).lower() for tag in labels_tags)

    nutriments = prod.get("nutriments") or {}
    health_score, rating_band, breakdown = score_nutriments(nutriments)

    sql = """
    INSERT INTO products (
        barcode,
        name,
        brand,
        domain,
        category_id,
        is_organic,
        image_url,
        health_score,
        rating_band,
        score_breakdown,
        verification_status,
        updated_at
    )
    VALUES (
        %(barcode)s,
        %(name)s,
        %(brand)s,
        'FOOD',
        %(category_id)s,
        %(is_organic)s,
        %(image_url)s,
        %(health_score)s,
        %(rating_band)s,
        %(score_breakdown)s::jsonb,
        'VERIFIED',
        now()
    )
    ON CONFLICT (barcode) DO UPDATE SET
        name = EXCLUDED.name,
        brand = EXCLUDED.brand,
        category_id = COALESCE(EXCLUDED.category_id, products.category_id),
        is_organic = EXCLUDED.is_organic,
        image_url = COALESCE(EXCLUDED.image_url, products.image_url),
        health_score = EXCLUDED.health_score,
        rating_band = EXCLUDED.rating_band,
        score_breakdown = EXCLUDED.score_breakdown,
        verification_status = EXCLUDED.verification_status,
        updated_at = now();
    """

    with conn.cursor() as cur:
        cur.execute(
            sql,
            {
                "barcode": barcode[:14],
                "name": name,
                "brand": brand,
                "category_id": category_id,
                "is_organic": is_organic,
                "image_url": image_url,
                "health_score": health_score,
                "rating_band": rating_band,
                "score_breakdown": json.dumps(breakdown),
            },
        )
    return True


def _to_float_or_none(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def upsert_nutrition_profile(
    conn: psycopg.Connection[Any],
    barcode: str,
    nutriments: dict[str, Any],
) -> None:
    energy_kcal = _to_float_or_none(nutriments.get("energy-kcal_100g"))
    sugars_g = _to_float_or_none(nutriments.get("sugars_100g"))
    saturated_fat_g = _to_float_or_none(nutriments.get("saturated-fat_100g"))

    sodium_mg = _to_float_or_none(nutriments.get("sodium_100g"))
    if sodium_mg is not None and sodium_mg <= 10.0:
        # Open Food Facts sometimes reports sodium in g/100g; convert g to mg when small.
        sodium_mg = round(sodium_mg * 1000.0, 2)
    if sodium_mg is None:
        salt_g = _to_float_or_none(nutriments.get("salt_100g"))
        if salt_g is not None:
            sodium_mg = round(salt_g * 400.0, 2)

    fiber_g = _to_float_or_none(nutriments.get("fiber_100g"))
    protein_g = _to_float_or_none(nutriments.get("proteins_100g"))
    fruits_veg_nuts_pct = _to_float_or_none(
        nutriments.get("fruits-vegetables-nuts-estimate-from-ingredients_100g")
    )

    sql = """
    INSERT INTO food_nutrition_profiles (
        barcode,
        energy_kcal,
        sugars_g,
        saturated_fat_g,
        sodium_mg,
        fiber_g,
        protein_g,
        fruits_veg_nuts_pct
    )
    VALUES (
        %(barcode)s,
        %(energy_kcal)s,
        %(sugars_g)s,
        %(saturated_fat_g)s,
        %(sodium_mg)s,
        %(fiber_g)s,
        %(protein_g)s,
        %(fruits_veg_nuts_pct)s
    )
    ON CONFLICT (barcode) DO UPDATE SET
        energy_kcal = EXCLUDED.energy_kcal,
        sugars_g = EXCLUDED.sugars_g,
        saturated_fat_g = EXCLUDED.saturated_fat_g,
        sodium_mg = EXCLUDED.sodium_mg,
        fiber_g = EXCLUDED.fiber_g,
        protein_g = EXCLUDED.protein_g,
        fruits_veg_nuts_pct = EXCLUDED.fruits_veg_nuts_pct;
    """

    with conn.cursor() as cur:
        cur.execute(
            sql,
            {
                "barcode": barcode[:14],
                "energy_kcal": energy_kcal,
                "sugars_g": sugars_g,
                "saturated_fat_g": saturated_fat_g,
                "sodium_mg": sodium_mg,
                "fiber_g": fiber_g,
                "protein_g": protein_g,
                "fruits_veg_nuts_pct": fruits_veg_nuts_pct,
            },
        )

def main() -> None:
    db_url = os.getenv("DATABASE_URL", DEFAULT_DB_URL)
    barcodes_env = os.getenv("OFF_BARCODES", "").strip()
    barcodes = (
        [b.strip() for b in barcodes_env.split(",") if b.strip()]
        if barcodes_env
        else SAMPLE_BARCODES
    )

    headers = {"User-Agent": "HealthScannerETL/0.1 (local-dev)"}
    seeded = 0

    with httpx.Client(headers=headers) as client, psycopg.connect(db_url) as conn:
        for barcode in barcodes:
            prod = fetch_product(client, barcode)
            if not prod:
                print(f"[SKIP] No Open Food Facts record for {barcode}")
                continue

            cat_name, slug = extract_category(prod)
            category_id = upsert_category(conn, cat_name, slug)

            if upsert_product(conn, barcode, prod, category_id):
                upsert_nutrition_profile(conn, barcode, prod.get("nutriments") or {})
                seeded += 1
                print(f"[OK] Upserted {barcode} ({prod.get('product_name', 'unnamed')}) [cat_id={category_id}]")

        conn.commit()

    print(f"Done. Upserted {seeded}/{len(barcodes)} products with nutrition profiles.")


if __name__ == "__main__":
    main()