-- ====================================================================
-- Migration: 20260929000001_initial_schema.sql
-- Description: Core schema, enums, triggers, RLS, and seed policies
-- ====================================================================

-- 1. EXTENSIONS
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 2. ENUM TYPES
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'user_role') THEN
        CREATE TYPE user_role AS ENUM ('customer', 'agent', 'admin');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'image_view') THEN
        CREATE TYPE image_view AS ENUM ('front', 'back', 'side', 'packaging', 'label', 'other');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'order_status') THEN
        CREATE TYPE order_status AS ENUM ('placed', 'shipped', 'delivered', 'cancelled');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'claim_status') THEN
        CREATE TYPE claim_status AS ENUM (
            'draft', 'auto_approved', 'auto_rejected', 'in_review',
            'awaiting_customer', 'agent_approved', 'agent_rejected',
            'partially_refunded', 'withdrawn'
        );
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'claim_type_enum') THEN
        CREATE TYPE claim_type_enum AS ENUM ('visual', 'functional');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'decision_source_enum') THEN
        CREATE TYPE decision_source_enum AS ENUM ('auto', 'agent');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'claim_priority') THEN
        CREATE TYPE claim_priority AS ENUM ('low', 'normal', 'high');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'conversation_mode') THEN
        CREATE TYPE conversation_mode AS ENUM ('bot', 'human', 'closed');
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'message_sender') THEN
        CREATE TYPE message_sender AS ENUM ('customer', 'bot', 'agent', 'system');
    END IF;
END $$;

-- 3. PROFILES TABLE (Linked to auth.users)
CREATE TABLE IF NOT EXISTS profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    role user_role NOT NULL DEFAULT 'customer',
    is_active BOOLEAN NOT NULL DEFAULT true,
    must_change_password BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Trigger to auto-create profile on auth.users signup
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO public.profiles (id, full_name, email, role, is_active, must_change_password)
    VALUES (
        NEW.id,
        COALESCE(NEW.raw_user_meta_data->>'full_name', split_part(NEW.email, '@', 1)),
        NEW.email,
        COALESCE((NEW.raw_user_meta_data->>'role')::user_role, 'customer'::user_role),
        true,
        COALESCE((NEW.raw_user_meta_data->>'must_change_password')::boolean, false)
    )
    ON CONFLICT (id) DO UPDATE
    SET full_name = EXCLUDED.full_name,
        email = EXCLUDED.email;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

-- 4. PRODUCTS & REFERENCE IMAGES
CREATE TABLE IF NOT EXISTS products (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    sku TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    brand TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT,
    price_inr NUMERIC(12, 2) NOT NULL CHECK (price_inr >= 0),
    attributes JSONB DEFAULT '{}'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS product_images (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    storage_path TEXT NOT NULL,
    view image_view NOT NULL DEFAULT 'front',
    source_url TEXT,
    license TEXT,
    attribution TEXT,
    sha256 TEXT,
    phash TEXT,
    embedding REAL[],
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 5. ORDERS & ORDER ITEMS
CREATE TABLE IF NOT EXISTS orders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_number TEXT UNIQUE NOT NULL,
    customer_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
    status order_status NOT NULL DEFAULT 'placed',
    placed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    delivered_at TIMESTAMPTZ,
    total_inr NUMERIC(12, 2) NOT NULL CHECK (total_inr >= 0)
);

CREATE TABLE IF NOT EXISTS order_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    order_id UUID NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id UUID NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_inr NUMERIC(12, 2) NOT NULL CHECK (unit_price_inr >= 0)
);

-- 6. CLAIMS & CLAIM IMAGES
CREATE TABLE IF NOT EXISTS claims (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    claim_number TEXT UNIQUE NOT NULL,
    order_item_id UUID NOT NULL REFERENCES order_items(id) ON DELETE RESTRICT,
    customer_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE RESTRICT,
    status claim_status NOT NULL DEFAULT 'draft',
    claim_type claim_type_enum NOT NULL DEFAULT 'visual',
    defect_text TEXT NOT NULL,
    defect_category TEXT,
    refund_amount_inr NUMERIC(12, 2) NOT NULL DEFAULT 0.00 CHECK (refund_amount_inr >= 0),
    decision_source decision_source_enum DEFAULT 'auto',
    reason_codes TEXT[] DEFAULT '{}',
    fraud_score INTEGER DEFAULT 0 CHECK (fraud_score >= 0 AND fraud_score <= 100),
    priority claim_priority NOT NULL DEFAULT 'normal',
    verification JSONB DEFAULT '{}'::jsonb,
    assigned_agent_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    sla_due_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at TIMESTAMPTZ,
    resolution_note TEXT
);

-- Partial unique index: Only one open claim allowed per order item
CREATE UNIQUE INDEX IF NOT EXISTS uq_open_claim_per_order_item
    ON claims (order_item_id)
    WHERE status IN ('draft', 'auto_approved', 'in_review', 'awaiting_customer', 'partially_refunded');

CREATE TABLE IF NOT EXISTS claim_images (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    claim_id UUID NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    storage_path TEXT NOT NULL,
    sha256 TEXT,
    phash TEXT,
    exif JSONB DEFAULT '{}'::jsonb,
    sightengine JSONB DEFAULT '{}'::jsonb,
    embedding REAL[],
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 7. CONVERSATIONS & MESSAGES
CREATE TABLE IF NOT EXISTS conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    customer_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    claim_id UUID REFERENCES claims(id) ON DELETE SET NULL,
    mode conversation_mode NOT NULL DEFAULT 'bot',
    state TEXT NOT NULL DEFAULT 'GREETING',
    context JSONB NOT NULL DEFAULT '{}'::jsonb,
    assigned_agent_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    sender_type message_sender NOT NULL,
    sender_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    content TEXT NOT NULL,
    attachments JSONB DEFAULT '[]'::jsonb,
    metadata JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 8. POLICIES, AUDIT LOG, AI LOGS, NOTIFICATIONS
CREATE TABLE IF NOT EXISTS policies (
    key TEXT PRIMARY KEY,
    value JSONB NOT NULL,
    description TEXT,
    updated_by UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit_log (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    actor_role TEXT,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT,
    before JSONB,
    after JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ai_call_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    claim_id UUID REFERENCES claims(id) ON DELETE SET NULL,
    layer TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    request_summary TEXT,
    raw_output TEXT,
    parsed JSONB,
    parse_ok BOOLEAN NOT NULL,
    latency_ms INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    read BOOLEAN NOT NULL DEFAULT false,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 9. ROW LEVEL SECURITY (RLS) POLICIES
ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE products ENABLE ROW LEVEL SECURITY;
ALTER TABLE product_images ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE order_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE claims ENABLE ROW LEVEL SECURITY;
ALTER TABLE claim_images ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE ai_call_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;

-- Helper function to get current user role
CREATE OR REPLACE FUNCTION public.current_user_role()
RETURNS TEXT AS $$
    SELECT role::text FROM public.profiles WHERE id = auth.uid();
$$ LANGUAGE sql STABLE SECURITY DEFINER;

-- Profiles Policies
DROP POLICY IF EXISTS "profiles_select_own_or_staff" ON profiles;
CREATE POLICY "profiles_select_own_or_staff" ON profiles
    FOR SELECT USING (
        auth.uid() = id OR public.current_user_role() IN ('agent', 'admin')
    );

DROP POLICY IF EXISTS "profiles_update_own_or_admin" ON profiles;
CREATE POLICY "profiles_update_own_or_admin" ON profiles
    FOR UPDATE USING (
        auth.uid() = id OR public.current_user_role() = 'admin'
    );

-- Products & Product Images Policies (Public read where active)
DROP POLICY IF EXISTS "products_public_select" ON products;
CREATE POLICY "products_public_select" ON products
    FOR SELECT USING (is_active = true OR public.current_user_role() = 'admin');

DROP POLICY IF EXISTS "products_admin_modify" ON products;
CREATE POLICY "products_admin_modify" ON products
    FOR ALL USING (public.current_user_role() = 'admin');

DROP POLICY IF EXISTS "product_images_public_select" ON product_images;
CREATE POLICY "product_images_public_select" ON product_images
    FOR SELECT USING (true);

DROP POLICY IF EXISTS "product_images_admin_modify" ON product_images;
CREATE POLICY "product_images_admin_modify" ON product_images
    FOR ALL USING (public.current_user_role() = 'admin');

-- Orders & Order Items Policies
DROP POLICY IF EXISTS "orders_select_own_or_staff" ON orders;
CREATE POLICY "orders_select_own_or_staff" ON orders
    FOR SELECT USING (
        customer_id = auth.uid() OR public.current_user_role() IN ('agent', 'admin')
    );

DROP POLICY IF EXISTS "order_items_select" ON order_items;
CREATE POLICY "order_items_select" ON order_items
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM orders
            WHERE orders.id = order_items.order_id
            AND (orders.customer_id = auth.uid() OR public.current_user_role() IN ('agent', 'admin'))
        )
    );

-- Claims Policies
DROP POLICY IF EXISTS "claims_select_policy" ON claims;
CREATE POLICY "claims_select_policy" ON claims
    FOR SELECT USING (
        customer_id = auth.uid()
        OR public.current_user_role() = 'admin'
        OR (public.current_user_role() = 'agent' AND (assigned_agent_id IS NULL OR assigned_agent_id = auth.uid()))
    );

DROP POLICY IF EXISTS "claims_customer_insert" ON claims;
CREATE POLICY "claims_customer_insert" ON claims
    FOR INSERT WITH CHECK (customer_id = auth.uid());

DROP POLICY IF EXISTS "claims_update_staff" ON claims;
CREATE POLICY "claims_update_staff" ON claims
    FOR UPDATE USING (
        public.current_user_role() IN ('agent', 'admin')
        OR (customer_id = auth.uid() AND status = 'draft')
    );

-- Claim Images Policies
DROP POLICY IF EXISTS "claim_images_select_policy" ON claim_images;
CREATE POLICY "claim_images_select_policy" ON claim_images
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM claims
            WHERE claims.id = claim_images.claim_id
            AND (claims.customer_id = auth.uid() OR public.current_user_role() IN ('agent', 'admin'))
        )
    );

-- Conversations & Messages Policies
DROP POLICY IF EXISTS "conversations_select_policy" ON conversations;
CREATE POLICY "conversations_select_policy" ON conversations
    FOR SELECT USING (
        customer_id = auth.uid()
        OR public.current_user_role() = 'admin'
        OR (public.current_user_role() = 'agent' AND (assigned_agent_id IS NULL OR assigned_agent_id = auth.uid()))
    );

DROP POLICY IF EXISTS "messages_select_policy" ON messages;
CREATE POLICY "messages_select_policy" ON messages
    FOR SELECT USING (
        EXISTS (
            SELECT 1 FROM conversations
            WHERE conversations.id = messages.conversation_id
            AND (conversations.customer_id = auth.uid() OR public.current_user_role() IN ('agent', 'admin'))
        )
    );

DROP POLICY IF EXISTS "messages_insert_policy" ON messages;
CREATE POLICY "messages_insert_policy" ON messages
    FOR INSERT WITH CHECK (
        EXISTS (
            SELECT 1 FROM conversations
            WHERE conversations.id = messages.conversation_id
            AND (conversations.customer_id = auth.uid() OR public.current_user_role() IN ('agent', 'admin'))
        )
    );

-- Policies Table (Admin edit, public read)
DROP POLICY IF EXISTS "policies_select" ON policies;
CREATE POLICY "policies_select" ON policies FOR SELECT USING (true);

DROP POLICY IF EXISTS "policies_admin_modify" ON policies;
CREATE POLICY "policies_admin_modify" ON policies
    FOR ALL USING (public.current_user_role() = 'admin');

-- Audit Log (Admin read only, append-only)
DROP POLICY IF EXISTS "audit_log_admin_select" ON audit_log;
CREATE POLICY "audit_log_admin_select" ON audit_log
    FOR SELECT USING (public.current_user_role() = 'admin');

-- Notifications
DROP POLICY IF EXISTS "notifications_select_own" ON notifications;
CREATE POLICY "notifications_select_own" ON notifications
    FOR SELECT USING (user_id = auth.uid());

DROP POLICY IF EXISTS "notifications_update_own" ON notifications;
CREATE POLICY "notifications_update_own" ON notifications
    FOR UPDATE USING (user_id = auth.uid());

-- 10. REALTIME PUBLICATION
DO $$ BEGIN
    ALTER PUBLICATION supabase_realtime ADD TABLE messages;
EXCEPTION WHEN OTHERS THEN NULL;
END $$;

DO $$ BEGIN
    ALTER PUBLICATION supabase_realtime ADD TABLE claims;
EXCEPTION WHEN OTHERS THEN NULL;
END $$;

DO $$ BEGIN
    ALTER PUBLICATION supabase_realtime ADD TABLE conversations;
EXCEPTION WHEN OTHERS THEN NULL;
END $$;

DO $$ BEGIN
    ALTER PUBLICATION supabase_realtime ADD TABLE notifications;
EXCEPTION WHEN OTHERS THEN NULL;
END $$;

-- 11. DEFAULT POLICIES SEED (Editable by admin)
INSERT INTO policies (key, value, description) VALUES
('refund_window_days', '30'::jsonb, 'Eligible claim window in days from delivery date'),
('auto_approve_max_amount_inr', '5000'::jsonb, 'Maximum INR value eligible for automated approval'),
('auto_approve_enabled', 'true'::jsonb, 'Master toggle for automated approval engine'),
('max_prior_approved_claims', '2'::jsonb, 'Maximum approved prior claims before routing to human review'),
('allow_auto_reject_on_fraud', 'false'::jsonb, 'Whether severe AI generation/stock photo flags trigger auto-reject or human review'),
('product_match_min_score', '0.75'::jsonb, 'Minimum visual cosine similarity score required for identity match'),
('sightengine_review_threshold', '0.40'::jsonb, 'Sightengine AI score above which review flag is raised'),
('sla_hours_normal', '24'::jsonb, 'SLA target hours for normal priority cases'),
('sla_hours_high', '4'::jsonb, 'SLA target hours for high priority cases'),
('eligible_visual_defects', '["crack", "shatter", "dent", "snapped_part", "tear", "stain_or_leak", "missing_part", "burn", "broken_seal"]'::jsonb, 'Damage types verifiable via visual evidence'),
('ineligible_reasons', '["buyer_remorse", "change_of_mind", "found_cheaper", "delayed_delivery_unopened", "ordered_wrong_item_by_mistake"]'::jsonb, 'Defect reasons ineligible for instant damage claim')
ON CONFLICT (key) DO UPDATE
SET value = EXCLUDED.value,
    description = EXCLUDED.description;
