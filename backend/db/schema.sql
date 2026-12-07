-- MediMatch catalogue schema (PostgreSQL).
--
-- Idempotent: every statement can be run again safely. Nothing here drops or
-- truncates data. Applied by app/catalogue_db.py (API startup and importer).
--
-- All C-DAC CDCI identifiers are stored as TEXT exactly as they appear in the
-- source files. They are never converted to numbers.
--
-- Statements are separated by a line containing only ";" so the file can be
-- executed one statement at a time by the pg8000 driver.

CREATE EXTENSION IF NOT EXISTS pg_trgm
;

-- Suppliers / manufacturers (SupplierMaster)
CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id   TEXT PRIMARY KEY CHECK (supplier_id ~ '^[0-9A-Za-z._-]{1,64}$'),
    supplier_name TEXT NOT NULL CHECK (btrim(supplier_name) <> ''),
    country       TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
)
;

-- Products (ProductMaster). In the source, one product identifier can appear
-- with several generics (strengths) and, in one case, two suppliers, so a
-- product carries no generic or supplier link: brands link to each directly.
CREATE TABLE IF NOT EXISTS products (
    product_id   TEXT PRIMARY KEY CHECK (product_id ~ '^[0-9A-Za-z._-]{1,64}$'),
    product_name TEXT NOT NULL CHECK (btrim(product_name) <> ''),
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
)
;

-- Generic formulation records (GenericMaster). Clinical text columns are
-- source metadata, not prescribing advice.
CREATE TABLE IF NOT EXISTS generics (
    generic_id                    TEXT PRIMARY KEY CHECK (generic_id ~ '^[0-9A-Za-z._-]{1,64}$'),
    generic_name                  TEXT NOT NULL CHECK (btrim(generic_name) <> ''),
    substance_identifiers         TEXT,   -- '+'-separated SubstanceMaster ids, as in source
    route_of_administration_codes TEXT,   -- '+'-separated route codes, as in source
    dose_form_identifiers         TEXT,   -- '+'-separated DrugFormMaster ids, as in source
    dose_form_names               TEXT,
    therapeutic_role              TEXT,
    indication                    TEXT,
    contra_indication             TEXT,
    interaction_with_drugs        TEXT,
    classification_of_drugs       TEXT,
    source_regulatory             TEXT,
    source_last_updated_on        DATE,
    created_at                    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                    TIMESTAMPTZ NOT NULL DEFAULT now()
)
;

-- Medicine brands (BrandMaster)
CREATE TABLE IF NOT EXISTS brands (
    brand_id               TEXT PRIMARY KEY CHECK (brand_id ~ '^[0-9A-Za-z._-]{1,64}$'),
    brand_name             TEXT NOT NULL CHECK (btrim(brand_name) <> ''),
    product_id             TEXT NOT NULL REFERENCES products (product_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    supplier_id            TEXT NOT NULL REFERENCES suppliers (supplier_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    generic_id             TEXT NOT NULL REFERENCES generics (generic_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    license_number         TEXT,
    license_status         TEXT NOT NULL DEFAULT 'UNKNOWN',
    excipient              TEXT,
    source_last_updated_on DATE,
    data_source            TEXT NOT NULL,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Lets comparison_group_brands prove a member shares the group's generic
    CONSTRAINT brands_brand_generic_key UNIQUE (brand_id, generic_id)
)
;

-- One comparison group per C-DAC Generic Identifier. demo_category is a
-- heuristic browsing label, not an official therapeutic classification.
CREATE TABLE IF NOT EXISTS comparison_groups (
    group_id                     TEXT PRIMARY KEY CHECK (group_id ~ '^[0-9A-Za-z._-]{1,64}$'),
    generic_id                   TEXT NOT NULL UNIQUE REFERENCES generics (generic_id) ON UPDATE CASCADE ON DELETE RESTRICT,
    demo_category                TEXT NOT NULL,
    selected_brand_count         SMALLINT NOT NULL CHECK (selected_brand_count BETWEEN 1 AND 4),
    available_source_brand_count INTEGER CHECK (available_source_brand_count >= 0),
    selection_rule               TEXT,
    comparison_scope             TEXT,
    comparison_note              TEXT,
    created_at                   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT comparison_groups_group_generic_key UNIQUE (group_id, generic_id)
)
;

-- Brand membership of a comparison group. The composite foreign keys make the
-- database itself guarantee that every member brand has the group's generic.
CREATE TABLE IF NOT EXISTS comparison_group_brands (
    group_id   TEXT NOT NULL,
    brand_id   TEXT NOT NULL,
    generic_id TEXT NOT NULL,
    position   SMALLINT NOT NULL CHECK (position BETWEEN 1 AND 4),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (group_id, brand_id),
    CONSTRAINT comparison_group_brands_position_key UNIQUE (group_id, position) DEFERRABLE INITIALLY DEFERRED,
    CONSTRAINT comparison_group_brands_brand_key UNIQUE (brand_id),
    CONSTRAINT comparison_group_brands_group_fk FOREIGN KEY (group_id, generic_id)
        REFERENCES comparison_groups (group_id, generic_id) ON UPDATE CASCADE ON DELETE CASCADE,
    CONSTRAINT comparison_group_brands_brand_fk FOREIGN KEY (brand_id, generic_id)
        REFERENCES brands (brand_id, generic_id) ON UPDATE CASCADE ON DELETE CASCADE
)
;

-- At commit time, every comparison group must hold exactly
-- selected_brand_count member brands (4 in this dataset).
CREATE OR REPLACE FUNCTION check_comparison_group_size() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    gid TEXT := CASE WHEN TG_OP = 'DELETE' THEN OLD.group_id ELSE NEW.group_id END;
    expected SMALLINT;
    actual INTEGER;
BEGIN
    SELECT selected_brand_count INTO expected FROM comparison_groups WHERE group_id = gid;
    IF NOT FOUND THEN
        RETURN NULL;  -- group itself was deleted
    END IF;
    SELECT count(*) INTO actual FROM comparison_group_brands WHERE group_id = gid;
    IF actual <> expected THEN
        RAISE EXCEPTION 'Comparison group % has % brands; expected %', gid, actual, expected
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$$
;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'comparison_group_brands_size_check') THEN
        CREATE CONSTRAINT TRIGGER comparison_group_brands_size_check
            AFTER INSERT OR UPDATE OR DELETE ON comparison_group_brands
            DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW EXECUTE FUNCTION check_comparison_group_size();
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'comparison_groups_size_check') THEN
        CREATE CONSTRAINT TRIGGER comparison_groups_size_check
            AFTER INSERT OR UPDATE ON comparison_groups
            DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW EXECUTE FUNCTION check_comparison_group_size();
    END IF;
END;
$$
;

-- Audit trail of catalogue imports (one row per run that changed or verified data)
CREATE TABLE IF NOT EXISTS dataset_imports (
    import_id        BIGSERIAL PRIMARY KEY,
    imported_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    catalogue_file   TEXT NOT NULL,
    catalogue_sha256 TEXT NOT NULL,
    groups_file      TEXT NOT NULL,
    groups_sha256    TEXT NOT NULL,
    summary          JSONB NOT NULL
)
;

-- Indexes for joins and search
CREATE INDEX IF NOT EXISTS brands_product_id_idx ON brands (product_id)
;
CREATE INDEX IF NOT EXISTS brands_supplier_id_idx ON brands (supplier_id)
;
CREATE INDEX IF NOT EXISTS brands_generic_id_idx ON brands (generic_id)
;
CREATE INDEX IF NOT EXISTS comparison_groups_category_idx ON comparison_groups (demo_category)
;
CREATE INDEX IF NOT EXISTS comparison_group_brands_generic_idx ON comparison_group_brands (generic_id)
;
CREATE INDEX IF NOT EXISTS brands_brand_name_trgm_idx ON brands USING gin (brand_name gin_trgm_ops)
;
CREATE INDEX IF NOT EXISTS products_product_name_trgm_idx ON products USING gin (product_name gin_trgm_ops)
;
CREATE INDEX IF NOT EXISTS generics_generic_name_trgm_idx ON generics USING gin (generic_name gin_trgm_ops)
;
CREATE INDEX IF NOT EXISTS suppliers_supplier_name_trgm_idx ON suppliers USING gin (supplier_name gin_trgm_ops)
;

-- ---------------------------------------------------------------------------
-- Ingredients and aliases (search normalisation)
--
-- Derived tables: rebuilt from the C-DAC generic names by app/aliases.py
-- ("sync"). The source tables above are never modified; generic_name keeps
-- the exact C-DAC text and these rows only point at it.
-- ---------------------------------------------------------------------------

-- One row per active moiety, keyed by its canonical (lower-case) name
CREATE TABLE IF NOT EXISTS ingredients (
    ingredient_id  BIGSERIAL PRIMARY KEY,
    canonical_name TEXT NOT NULL UNIQUE CHECK (canonical_name = lower(btrim(canonical_name)) AND canonical_name <> ''),
    display_name   TEXT NOT NULL,
    in_catalogue   BOOLEAN NOT NULL DEFAULT FALSE,  -- appears in at least one C-DAC generic
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
)
;

-- The parsed composition of each C-DAC generic: ingredient + exact strength
CREATE TABLE IF NOT EXISTS generic_ingredients (
    generic_id         TEXT NOT NULL REFERENCES generics (generic_id) ON UPDATE CASCADE ON DELETE CASCADE,
    position           SMALLINT NOT NULL CHECK (position >= 1),
    ingredient_id      BIGINT NOT NULL REFERENCES ingredients (ingredient_id) ON DELETE RESTRICT,
    written_name       TEXT NOT NULL,    -- the ingredient text exactly as in generic_name
    salt               TEXT,
    strength_key       TEXT,             -- normalised, e.g. '650 mg', '25 mg/mL' (exact, never rounded)
    strength_number    NUMERIC,          -- the number as written in the C-DAC name, e.g. 650
    strength_display   TEXT,             -- as written, e.g. '650 mg'
    PRIMARY KEY (generic_id, position),
    UNIQUE (generic_id, ingredient_id)
)
;

-- Dosage form / route / release class parsed from each generic's dose form
CREATE TABLE IF NOT EXISTS generic_formulations (
    generic_id       TEXT PRIMARY KEY REFERENCES generics (generic_id) ON UPDATE CASCADE ON DELETE CASCADE,
    form_class       TEXT,
    route_class      TEXT,
    release_class    TEXT NOT NULL,
    ingredient_count SMALLINT NOT NULL CHECK (ingredient_count >= 1),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
)
;

-- Names a user may search with. Each row points at exactly one ingredient or
-- one C-DAC product. A combination brand (e.g. amoxicillin + clavulanic acid)
-- is one alias text with one row per ingredient. Only 'approved' rows are
-- used for search; 'pending' rows wait for human review.
CREATE TABLE IF NOT EXISTS medicine_aliases (
    alias_id         BIGSERIAL PRIMARY KEY,
    alias            TEXT NOT NULL CHECK (btrim(alias) <> ''),
    alias_normalized TEXT NOT NULL CHECK (alias_normalized = lower(btrim(alias_normalized)) AND alias_normalized <> ''),
    alias_type       TEXT NOT NULL CHECK (alias_type IN ('generic_name', 'brand_name', 'synonym', 'spelling_variant', 'ocr_variant')),
    ingredient_id    BIGINT REFERENCES ingredients (ingredient_id) ON DELETE CASCADE,
    product_id       TEXT REFERENCES products (product_id) ON UPDATE CASCADE ON DELETE CASCADE,
    source           TEXT NOT NULL CHECK (source IN ('cdci', 'curated')),
    source_reference TEXT,
    review_status    TEXT NOT NULL CHECK (review_status IN ('approved', 'pending', 'rejected', 'withdrawn')),
    notes            TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT medicine_aliases_one_target CHECK (num_nonnulls(ingredient_id, product_id) = 1),
    -- C-DAC product names are brand aliases of their product; curated brand
    -- aliases (brands not in the catalogue) point at ingredients instead
    CONSTRAINT medicine_aliases_product_is_cdci_brand CHECK (product_id IS NULL OR (alias_type = 'brand_name' AND source = 'cdci')),
    CONSTRAINT medicine_aliases_curated_needs_reference CHECK (source = 'cdci' OR source_reference IS NOT NULL),
    CONSTRAINT medicine_aliases_unique UNIQUE NULLS NOT DISTINCT (alias_normalized, alias_type, ingredient_id, product_id)
)
;
CREATE INDEX IF NOT EXISTS medicine_aliases_normalized_idx ON medicine_aliases (alias_normalized) WHERE review_status = 'approved'
;
CREATE INDEX IF NOT EXISTS generic_ingredients_ingredient_idx ON generic_ingredients (ingredient_id)
;

-- Verified strength shorthand for combination products, e.g. "625 mg" for
-- amoxicillin 500 mg + clavulanic acid 125 mg. Loaded from the reviewed list
-- data/aliases/combination_shorthands.csv; only 'approved' rows are used.
-- Strengths are never added together to guess a shorthand.
CREATE TABLE IF NOT EXISTS combination_shorthands (
    shorthand_id      BIGSERIAL PRIMARY KEY,
    shorthand_key     TEXT NOT NULL,   -- normalised shorthand strength, e.g. '625 mg'
    shorthand_display TEXT NOT NULL,   -- as written, e.g. '625 mg'
    ingredient_set    TEXT NOT NULL,   -- sorted canonical names joined by '+'
    review_status     TEXT NOT NULL CHECK (review_status IN ('approved', 'pending', 'rejected', 'withdrawn')),
    source_reference  TEXT NOT NULL CHECK (btrim(source_reference) <> ''),
    notes             TEXT,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT combination_shorthands_unique UNIQUE (ingredient_set, shorthand_key)
)
;
CREATE TABLE IF NOT EXISTS combination_shorthand_components (
    shorthand_id     BIGINT NOT NULL REFERENCES combination_shorthands (shorthand_id) ON DELETE CASCADE,
    ingredient_id    BIGINT NOT NULL REFERENCES ingredients (ingredient_id) ON DELETE RESTRICT,
    strength_key     TEXT NOT NULL,
    strength_display TEXT NOT NULL,
    PRIMARY KEY (shorthand_id, ingredient_id)
)
;
