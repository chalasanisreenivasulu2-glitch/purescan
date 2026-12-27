BEGIN;

CREATE TABLE categories (
    category_id SERIAL PRIMARY KEY,
    parent_id INT REFERENCES categories(category_id) ON DELETE SET NULL,
    slug VARCHAR(100) UNIQUE NOT NULL,
    name VARCHAR(150) NOT NULL,
    domain VARCHAR(20) NOT NULL CHECK (domain IN ('FOOD', 'COSMETIC'))
);

CREATE TABLE products (
    barcode VARCHAR(14) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    brand VARCHAR(150),
    domain VARCHAR(20) NOT NULL CHECK (domain IN ('FOOD', 'COSMETIC')),
    category_id INT REFERENCES categories(category_id) ON DELETE SET NULL,
    is_organic BOOLEAN DEFAULT FALSE,
    image_url TEXT,
    health_score SMALLINT CHECK (health_score BETWEEN 0 AND 100),
    rating_band VARCHAR(20) CHECK (rating_band IN ('EXCELLENT', 'GOOD', 'POOR', 'BAD')),
    score_breakdown JSONB,
    verification_status VARCHAR(20) DEFAULT 'PENDING' CHECK (verification_status IN ('VERIFIED', 'CROWDSOURCED', 'PENDING')),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE food_nutrition_profiles (
    barcode VARCHAR(14) PRIMARY KEY REFERENCES products(barcode) ON DELETE CASCADE,
    energy_kcal NUMERIC(7,2),
    sugars_g NUMERIC(6,2),
    saturated_fat_g NUMERIC(6,2),
    sodium_mg NUMERIC(8,2),
    fiber_g NUMERIC(6,2),
    protein_g NUMERIC(6,2),
    fruits_veg_nuts_pct NUMERIC(5,2)
);

CREATE TABLE canonical_substances (
    substance_id SERIAL PRIMARY KEY,
    canonical_name VARCHAR(200) UNIQUE NOT NULL,
    cas_number VARCHAR(50),
    e_number VARCHAR(20),
    risk_level SMALLINT NOT NULL CHECK (risk_level BETWEEN 0 AND 3),
    hazard_tags TEXT[] DEFAULT '{}',
    scientific_summary TEXT,
    references_json JSONB DEFAULT '[]'::jsonb,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE substance_aliases (
    alias_name VARCHAR(255) PRIMARY KEY,
    substance_id INT NOT NULL REFERENCES canonical_substances(substance_id) ON DELETE CASCADE
);

CREATE TABLE product_substances (
    barcode VARCHAR(14) REFERENCES products(barcode) ON DELETE CASCADE,
    substance_id INT REFERENCES canonical_substances(substance_id) ON DELETE RESTRICT,
    position_index SMALLINT NOT NULL,
    PRIMARY KEY (barcode, substance_id)
);

COMMIT;
