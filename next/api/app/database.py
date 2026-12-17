import json
from pathlib import Path

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from .config import DATABASE_URL


def connect():
    connection = psycopg.connect(DATABASE_URL, row_factory=dict_row)
    register_vector(connection)
    return connection


def initialize_category_profiles(connection):
    """Seed once. Later restarts must preserve saved rules and opt-outs."""
    if connection.execute("SELECT 1 FROM schema_migrations WHERE version = 3").fetchone():
        return
    connection.execute("""
        ALTER TABLE categories ADD COLUMN IF NOT EXISTS origin TEXT NOT NULL DEFAULT 'custom'
            CHECK (origin IN ('custom', 'starter', 'system', 'imported'))
    """)
    connection.execute("""
        INSERT INTO categories (name, origin) VALUES ('Unsorted', 'system')
        ON CONFLICT (name) DO UPDATE SET origin='system', auto_assign_since=NULL
    """)
    starters = json.loads(Path(__file__).with_name("starter_categories.json").read_text(encoding="utf-8"))
    for name, keywords in starters.items():
        connection.execute("""
            INSERT INTO categories (name, origin, keywords) VALUES (%s, 'starter', %s)
            ON CONFLICT (name) DO UPDATE SET origin='starter',
                keywords=coalesce(categories.keywords, EXCLUDED.keywords)
        """, (name, keywords))
    # Untouched categories from before the rules editor had null keywords.
    # A saved rule (including an empty keyword list) keeps its explicit setting.
    connection.execute("""
        UPDATE categories SET auto_assign_since=now()
        WHERE origin='custom' AND keywords IS NULL AND auto_assign_since IS NULL
    """)
    connection.execute("""
        INSERT INTO categories (name, origin)
        SELECT DISTINCT btrim(category), 'imported' FROM screenshots WHERE btrim(category) <> ''
        ON CONFLICT (name) DO NOTHING
    """)
    connection.execute("UPDATE categories SET keywords='{}' WHERE keywords IS NULL")
    connection.execute("ALTER TABLE categories ALTER COLUMN keywords SET DEFAULT '{}', ALTER COLUMN keywords SET NOT NULL")
    connection.execute("INSERT INTO schema_migrations (version) VALUES (3)")


def initialize_category_management(connection):
    if connection.execute("SELECT 1 FROM schema_migrations WHERE version=4").fetchone():
        return
    # A permanent ID addresses a profile, even after a rename. Keep category
    # text queryable by the existing search index and cascade changes atomically.
    connection.execute("""
        ALTER TABLE categories
          ADD COLUMN id UUID NOT NULL DEFAULT gen_random_uuid() UNIQUE,
          ADD COLUMN aliases TEXT[] NOT NULL DEFAULT '{}',
          ADD COLUMN archived_at TIMESTAMPTZ,
          ADD COLUMN merged_into UUID REFERENCES categories(id)
    """)
    connection.execute("CREATE UNIQUE INDEX categories_case_idx ON categories(lower(name))")
    connection.execute("""
        ALTER TABLE screenshots ADD CONSTRAINT screenshots_category_fk
        FOREIGN KEY (category) REFERENCES categories(name) ON UPDATE CASCADE
    """)
    connection.execute("""
        ALTER TABLE category_feedback
          DROP CONSTRAINT category_feedback_category_fkey,
          ADD CONSTRAINT category_feedback_category_fk FOREIGN KEY (category)
              REFERENCES categories(name) ON UPDATE CASCADE,
          ADD CONSTRAINT category_feedback_previous_fk FOREIGN KEY (previous_category)
              REFERENCES categories(name) ON UPDATE CASCADE
    """)
    connection.execute("""
        CREATE TABLE category_merge_undo (
            singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
            id UUID NOT NULL DEFAULT gen_random_uuid(),
            source_id UUID NOT NULL REFERENCES categories(id),
            target_id UUID NOT NULL REFERENCES categories(id),
            snapshot JSONB NOT NULL, after_hash TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE OR REPLACE FUNCTION mindvault_forget_merge() RETURNS trigger AS $$
        BEGIN
            DELETE FROM category_merge_undo;
            RETURN NULL;
        END;
        $$ LANGUAGE plpgsql
    """)
    connection.execute("""
        CREATE TRIGGER forget_merge_on_delete AFTER DELETE ON screenshots
        FOR EACH STATEMENT EXECUTE FUNCTION mindvault_forget_merge()
    """)
    connection.execute("INSERT INTO schema_migrations (version) VALUES (4)")


def initialize_actions(connection):
    if connection.execute("SELECT 1 FROM schema_migrations WHERE version=6").fetchone():
        return
    connection.execute("""
        CREATE TABLE knowledge_actions (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            kind TEXT NOT NULL CHECK (kind IN ('task','decision','draft','experiment')),
            title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 180),
            details TEXT NOT NULL DEFAULT '',
            goal_id UUID REFERENCES goals(id) ON DELETE SET NULL,
            origin TEXT NOT NULL CHECK (origin IN ('library','answer','topic','briefing','recommendation','actions')),
            question TEXT NOT NULL DEFAULT '',
            answer TEXT NOT NULL DEFAULT '',
            source_count INTEGER NOT NULL CHECK (source_count BETWEEN 1 AND 20),
            review_on DATE,
            status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','pending_review','completed','cancelled')),
            done_at TIMESTAMPTZ,
            outcome TEXT CHECK (outcome IN ('worked','partial','didnt_work')),
            result TEXT NOT NULL DEFAULT '',
            learn BOOLEAN NOT NULL DEFAULT FALSE,
            reviewed_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            version INTEGER NOT NULL DEFAULT 1,
            CHECK ((status IN ('pending_review','completed')) = (done_at IS NOT NULL)),
            CHECK ((status='completed') = (outcome IS NOT NULL)),
            CHECK ((status='completed') = (reviewed_at IS NOT NULL)),
            CHECK (status='completed' OR (result='' AND NOT learn))
        )
    """)
    connection.execute("""
        CREATE TABLE action_sources (
            action_id UUID NOT NULL REFERENCES knowledge_actions(id) ON DELETE CASCADE,
            screenshot_id UUID NOT NULL REFERENCES screenshots(id) ON DELETE CASCADE,
            position SMALLINT NOT NULL,
            citation SMALLINT,
            PRIMARY KEY (action_id, screenshot_id),
            UNIQUE (action_id, position)
        )
    """)
    connection.execute("CREATE INDEX action_sources_screenshot_idx ON action_sources(screenshot_id)")
    connection.execute("CREATE INDEX actions_review_idx ON knowledge_actions(status, review_on)")
    # A saved answer can quote any of its sources. Forget the entire snapshot
    # when any one disappears. The owner's action and result remain independent.
    connection.execute("""
        CREATE FUNCTION mindvault_forget_action_answer() RETURNS trigger AS $$
        BEGIN
            UPDATE knowledge_actions SET answer='', question='', version=version+1, updated_at=now()
            WHERE id IN (SELECT action_id FROM action_sources WHERE screenshot_id=OLD.id);
            RETURN OLD;
        END;
        $$ LANGUAGE plpgsql
    """)
    connection.execute("""
        CREATE TRIGGER forget_action_answer BEFORE DELETE ON screenshots
        FOR EACH ROW EXECUTE FUNCTION mindvault_forget_action_answer()
    """)
    connection.execute("INSERT INTO schema_migrations (version) VALUES (6)")


def initialize_database() -> None:
    # A fresh database doesn't have a vector type yet. The normal connection
    # factory registers it, so bootstrap extensions on a plain connection.
    with psycopg.connect(DATABASE_URL, row_factory=dict_row) as connection:
        connection.execute("CREATE EXTENSION IF NOT EXISTS vector")
        connection.execute("CREATE EXTENSION IF NOT EXISTS pg_pinecone")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS goals (
                id UUID PRIMARY KEY,
                name TEXT NOT NULL,
                kind TEXT NOT NULL CHECK (kind IN ('goal', 'project')),
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS goals_name_kind_idx ON goals (lower(name), kind)")
        connection.execute("ALTER TABLE goals ADD COLUMN IF NOT EXISTS intent TEXT NOT NULL DEFAULT ''")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS screenshots (
                id UUID PRIMARY KEY,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL UNIQUE,
                media_type TEXT NOT NULL,
                byte_size BIGINT NOT NULL,
                sha256 TEXT NOT NULL UNIQUE,
                imported_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                extracted_text TEXT NOT NULL DEFAULT '',
                text_status TEXT NOT NULL DEFAULT 'Text extracted',
                category TEXT NOT NULL DEFAULT 'Unsorted',
                tags TEXT[] NOT NULL DEFAULT '{}',
                embedding vector(768)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS categories (
                name TEXT PRIMARY KEY,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        connection.execute("""
            ALTER TABLE categories
                ADD COLUMN IF NOT EXISTS description TEXT NOT NULL DEFAULT '',
                ADD COLUMN IF NOT EXISTS keywords TEXT[],
                ADD COLUMN IF NOT EXISTS profile_embedding vector(768),
                ADD COLUMN IF NOT EXISTS auto_assign_since TIMESTAMPTZ
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS category_feedback (
                screenshot_id UUID NOT NULL REFERENCES screenshots(id) ON DELETE CASCADE,
                category TEXT NOT NULL REFERENCES categories(name) ON DELETE CASCADE,
                decision TEXT NOT NULL CHECK (decision IN ('accepted', 'rejected')),
                previous_category TEXT,
                previous_status TEXT,
                batch_id UUID,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                PRIMARY KEY (screenshot_id, category)
            )
        """)
        connection.execute("CREATE INDEX IF NOT EXISTS category_feedback_batch_idx ON category_feedback(batch_id)")
        connection.execute("ALTER TABLE screenshots ADD COLUMN IF NOT EXISTS why_saved TEXT NOT NULL DEFAULT ''")
        connection.execute("ALTER TABLE screenshots ADD COLUMN IF NOT EXISTS goal_id UUID REFERENCES goals(id) ON DELETE SET NULL")
        connection.execute("ALTER TABLE screenshots ADD COLUMN IF NOT EXISTS goal_linked_at TIMESTAMPTZ")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS goal_recommendations (
                goal_id UUID NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
                screenshot_id UUID NOT NULL REFERENCES screenshots(id) ON DELETE CASCADE,
                first_shown_at TIMESTAMPTZ,
                last_shown_at TIMESTAMPTZ,
                snoozed_until TIMESTAMPTZ,
                rating TEXT CHECK (rating IN ('useful', 'off_topic')),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                PRIMARY KEY (goal_id, screenshot_id)
            )
        """)
        # Existing goals, ratings and reminder dates must survive upgrades.
        connection.execute("""
            ALTER TABLE goal_recommendations
                ADD COLUMN IF NOT EXISTS open_count INTEGER NOT NULL DEFAULT 0,
                ADD COLUMN IF NOT EXISTS last_opened_at TIMESTAMPTZ,
                ADD COLUMN IF NOT EXISTS applied_at TIMESTAMPTZ
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS screenshot_activity (
                screenshot_id UUID PRIMARY KEY REFERENCES screenshots(id) ON DELETE CASCADE,
                open_count INTEGER NOT NULL DEFAULT 0,
                last_opened_at TIMESTAMPTZ,
                applied_at TIMESTAMPTZ,
                rating TEXT CHECK (rating IN ('useful', 'off_topic')),
                snoozed_until TIMESTAMPTZ,
                first_shown_at TIMESTAMPTZ,
                last_shown_at TIMESTAMPTZ,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS daily_briefing_items (
                briefing_date DATE NOT NULL,
                position SMALLINT NOT NULL,
                screenshot_id UUID NOT NULL REFERENCES screenshots(id) ON DELETE CASCADE,
                kind TEXT NOT NULL,
                related_id UUID REFERENCES screenshots(id) ON DELETE SET NULL,
                goal_id UUID REFERENCES goals(id) ON DELETE SET NULL,
                PRIMARY KEY (briefing_date, position),
                UNIQUE (briefing_date, screenshot_id)
            )
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS learning_preferences (
                singleton BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (singleton),
                remember_opens BOOLEAN NOT NULL DEFAULT TRUE
            )
        """)
        connection.execute("INSERT INTO learning_preferences DEFAULT VALUES ON CONFLICT DO NOTHING")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS feedback_events (
                id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
                screenshot_id UUID NOT NULL REFERENCES screenshots(id) ON DELETE CASCADE,
                goal_id UUID REFERENCES goals(id) ON DELETE CASCADE,
                action TEXT NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        connection.execute("ALTER TABLE screenshots ADD COLUMN IF NOT EXISTS title TEXT NOT NULL DEFAULT ''")
        connection.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
        migration = connection.execute("SELECT 1 FROM schema_migrations WHERE version = 1").fetchone()
        if not migration:
            connection.execute("ALTER TABLE screenshots ADD COLUMN IF NOT EXISTS review_status TEXT")
            connection.execute("""
                UPDATE screenshots SET review_status = CASE
                    WHEN category = 'Unsorted' THEN 'needs_review' ELSE 'suggested' END
                WHERE review_status IS NULL
            """)
            connection.execute("ALTER TABLE screenshots ALTER COLUMN review_status SET DEFAULT 'needs_review'")
            connection.execute("ALTER TABLE screenshots ALTER COLUMN review_status SET NOT NULL")
            connection.execute("ALTER TABLE screenshots ADD COLUMN IF NOT EXISTS tags_text TEXT NOT NULL DEFAULT ''")
            connection.execute("UPDATE screenshots SET tags_text = array_to_string(tags, ' ')")
            connection.execute("""
                CREATE OR REPLACE FUNCTION mindvault_sync_screenshot_tags() RETURNS trigger AS $$
                BEGIN
                    NEW.tags_text := array_to_string(NEW.tags, ' ');
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql
            """)
            connection.execute("DROP TRIGGER IF EXISTS screenshots_sync_tags ON screenshots")
            connection.execute("""
                CREATE TRIGGER screenshots_sync_tags BEFORE INSERT OR UPDATE OF tags ON screenshots
                FOR EACH ROW EXECUTE FUNCTION mindvault_sync_screenshot_tags()
            """)
            connection.execute("""
                CREATE INDEX IF NOT EXISTS screenshots_all_fts_idx
                ON screenshots USING GIN (to_tsvector('english',
                    coalesce(extracted_text, '') || ' ' || coalesce(why_saved, '') || ' ' ||
                    coalesce(original_name, '') || ' ' || coalesce(title, '') || ' ' ||
                    coalesce(category, '') || ' ' || coalesce(tags_text, '')))
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS insight_feedback (
                    left_id UUID NOT NULL REFERENCES screenshots(id) ON DELETE CASCADE,
                    right_id UUID NOT NULL REFERENCES screenshots(id) ON DELETE CASCADE,
                    state TEXT NOT NULL CHECK (state IN ('saved', 'dismissed')),
                    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                    PRIMARY KEY (left_id, right_id),
                    CHECK (left_id < right_id)
                )
            """)
            connection.execute("INSERT INTO schema_migrations (version) VALUES (1)")
        migration = connection.execute("SELECT 1 FROM schema_migrations WHERE version = 2").fetchone()
        if not migration:
            connection.execute("ALTER TABLE screenshots ADD COLUMN IF NOT EXISTS embedding_status TEXT")
            connection.execute("""
                UPDATE screenshots SET embedding_status = CASE
                    WHEN embedding IS NOT NULL THEN 'ready'
                    WHEN length(btrim(extracted_text)) > 0 THEN 'unavailable'
                    ELSE 'not_applicable' END
                WHERE embedding_status IS NULL
            """)
            connection.execute("ALTER TABLE screenshots ALTER COLUMN embedding_status SET DEFAULT 'pending'")
            connection.execute("ALTER TABLE screenshots ALTER COLUMN embedding_status SET NOT NULL")
            connection.execute("INSERT INTO schema_migrations (version) VALUES (2)")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS topic_feedback (
                topic_id UUID PRIMARY KEY REFERENCES screenshots(id) ON DELETE CASCADE,
                state TEXT NOT NULL CHECK (state IN ('saved', 'dismissed')),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """)
        initialize_category_profiles(connection)
        initialize_category_management(connection)
        # A discovery decision only needs membership. Originals, OCR and notes
        # stay on the screenshot and deleting a screenshot forgets its membership.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS category_discovery_members (
                group_key TEXT NOT NULL,
                screenshot_id UUID NOT NULL REFERENCES screenshots(id) ON DELETE CASCADE,
                category_id UUID REFERENCES categories(id),
                PRIMARY KEY(group_key, screenshot_id)
            )
        """)
        connection.execute("INSERT INTO schema_migrations (version) VALUES (5) ON CONFLICT DO NOTHING")
        initialize_actions(connection)
        connection.execute("""
            ALTER TABLE screenshots
                ADD COLUMN IF NOT EXISTS visual_context JSONB,
                ADD COLUMN IF NOT EXISTS visual_embedding vector(768)
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS screenshots_fts_idx
            ON screenshots USING GIN (to_tsvector('english', extracted_text))
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS screenshots_context_fts_idx
            ON screenshots USING GIN (to_tsvector('english', coalesce(extracted_text, '') || ' ' || coalesce(why_saved, '')))
        """)
        exists = connection.execute(
            "SELECT to_regclass('public.screenshots_embedding_idx') AS index_name"
        ).fetchone()["index_name"]
        if not exists:
            connection.execute("""
                SELECT pinecone.create_index(
                    'public.screenshots', 'embedding',
                    index_name => 'screenshots_embedding_idx', metric => 'cosine'
                )
            """)
