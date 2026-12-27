BEGIN;

CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX idx_products_category_score
    ON products (category_id, health_score DESC)
    WHERE verification_status = 'VERIFIED';

CREATE INDEX idx_product_substances_sub_id
    ON product_substances (substance_id);

CREATE INDEX idx_products_name_trgm
    ON products USING gin (name gin_trgm_ops);

CREATE INDEX idx_substance_aliases_sub_id
    ON substance_aliases (substance_id);

COMMIT;
