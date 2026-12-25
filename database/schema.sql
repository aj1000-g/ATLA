-- ============================================================================
-- ALTA DATABASE ARCHITECTURE (Supabase / PostgreSQL)
-- Complete Production Schema for 18 Modules with Strict RLS & Data Invariants
-- ============================================================================

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================================================
-- 1. ENUMS & DOMAINS
-- ============================================================================
CREATE TYPE user_role AS ENUM ('student', 'mentor', 'admin');
CREATE TYPE difficulty_level AS ENUM ('introductory', 'foundational', 'intermediate', 'advanced');
CREATE TYPE task_status AS ENUM ('pending', 'in_progress', 'completed', 'skipped');
CREATE TYPE hint_stage AS ENUM ('conceptual', 'directional', 'logic', 'pseudocode', 'solution');
CREATE TYPE submission_verdict AS ENUM ('accepted', 'wrong_answer', 'time_limit_exceeded', 'memory_limit_exceeded', 'runtime_error', 'compilation_error');
CREATE TYPE badge_tier AS ENUM ('common', 'rare', 'epic', 'legendary');
CREATE TYPE certificate_status AS ENUM ('not_eligible', 'in_progress', 'eligible', 'issued', 'revoked');
CREATE TYPE challenge_status AS ENUM ('active', 'completed', 'failed');

-- ============================================================================
-- 2. USERS & PROFILES (Linked to Supabase Auth)
-- ============================================================================
CREATE TABLE profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    username TEXT UNIQUE NOT NULL,
    full_name TEXT NOT NULL,
    avatar_url TEXT,
    role user_role DEFAULT 'student',
    preferred_language TEXT DEFAULT 'python',
    level INT DEFAULT 1,
    current_xp INT DEFAULT 0,
    current_streak INT DEFAULT 0,
    longest_streak INT DEFAULT 0,
    last_active_date DATE DEFAULT CURRENT_DATE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- 3. CODING PROBLEMS (Curriculum & Custom Inputs)
-- ============================================================================
CREATE TABLE coding_problems (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    slug TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    category TEXT NOT NULL, -- 'arrays', 'hash_maps', 'two_pointers', etc.
    difficulty difficulty_level NOT NULL,
    starter_code JSONB NOT NULL DEFAULT '{}'::jsonb, -- { "python": "...", "javascript": "..." }
    public_test_cases JSONB NOT NULL DEFAULT '[]'::jsonb,
    hidden_test_cases JSONB NOT NULL DEFAULT '[]'::jsonb, -- Never exposed to client
    constraints TEXT[] DEFAULT ARRAY[]::TEXT[],
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- 4. LEARNING SESSIONS
-- ============================================================================
CREATE TABLE learning_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    problem_id UUID NOT NULL REFERENCES coding_problems(id) ON DELETE CASCADE,
    initial_level difficulty_level DEFAULT 'intermediate',
    detected_weakness_summary TEXT,
    is_problem_unlocked BOOLEAN DEFAULT FALSE,
    started_at TIMESTAMPTZ DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

-- ============================================================================
-- 5. AI CONVERSATION HISTORY (Diagnostic & Mentorship)
-- ============================================================================
CREATE TABLE ai_conversations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES learning_sessions(id) ON DELETE CASCADE,
    sender TEXT NOT NULL, -- 'ai' or 'user'
    message_content TEXT NOT NULL,
    code_snippet TEXT,
    diagnostic_step INT DEFAULT 1,
    detected_cognitive_gap TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- 6. SKILL PROFILES & ASSESSMENTS
-- ============================================================================
CREATE TABLE skill_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    skill_name TEXT NOT NULL, -- 'Array Traversal', 'Hash Map Indexing', etc.
    mastery_percentage INT DEFAULT 0 CHECK (mastery_percentage BETWEEN 0 AND 100),
    confidence_score NUMERIC(3, 2) DEFAULT 0.0,
    last_evaluated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, skill_name)
);

CREATE TABLE skill_assessments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES learning_sessions(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    skill_name TEXT NOT NULL,
    prior_mastery INT,
    posterior_mastery INT,
    evidence_reasoning TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- 7. GENERATED CODING TASKS (Validated AI Micro-Drills)
-- ============================================================================
CREATE TABLE generated_coding_tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES learning_sessions(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    target_skill TEXT NOT NULL,
    difficulty difficulty_level NOT NULL,
    task_description TEXT NOT NULL,
    starter_code TEXT NOT NULL,
    public_test_cases JSONB NOT NULL DEFAULT '[]'::jsonb,
    hidden_test_cases JSONB NOT NULL DEFAULT '[]'::jsonb, -- Verified on server
    is_mandatory BOOLEAN DEFAULT TRUE,
    validation_status TEXT DEFAULT 'verified', -- 'verified', 'flagged'
    order_index INT NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- 8. TASK DEPENDENCIES (Topological Prerequisites)
-- ============================================================================
CREATE TABLE task_dependencies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID NOT NULL REFERENCES generated_coding_tasks(id) ON DELETE CASCADE,
    prerequisite_task_id UUID NOT NULL REFERENCES generated_coding_tasks(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(task_id, prerequisite_task_id)
);

-- ============================================================================
-- 9. CODE SUBMISSIONS & TEST RESULTS
-- ============================================================================
CREATE TABLE code_submissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    session_id UUID REFERENCES learning_sessions(id) ON DELETE SET NULL,
    task_id UUID REFERENCES generated_coding_tasks(id) ON DELETE SET NULL,
    problem_id UUID REFERENCES coding_problems(id) ON DELETE SET NULL,
    code TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'python',
    verdict submission_verdict NOT NULL,
    execution_time_ms INT,
    memory_used_kb INT,
    hints_used_count INT DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE test_results (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id UUID NOT NULL REFERENCES code_submissions(id) ON DELETE CASCADE,
    test_case_index INT NOT NULL,
    is_hidden BOOLEAN DEFAULT FALSE,
    passed BOOLEAN NOT NULL,
    expected_output TEXT,
    actual_output TEXT,
    execution_time_ms INT,
    error_message TEXT
);

-- ============================================================================
-- 10. HINT USAGE (Anti-Punishment & Independence Tracking)
-- ============================================================================
CREATE TABLE hint_usages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    session_id UUID NOT NULL REFERENCES learning_sessions(id) ON DELETE CASCADE,
    problem_id UUID NOT NULL REFERENCES coding_problems(id) ON DELETE CASCADE,
    stage hint_stage NOT NULL,
    hint_content TEXT NOT NULL,
    unlocked_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- 11. LEARNING PROGRESS & UNLOCK VERIFICATION
-- ============================================================================
CREATE TABLE learning_progress (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    session_id UUID NOT NULL REFERENCES learning_sessions(id) ON DELETE CASCADE,
    task_id UUID NOT NULL REFERENCES generated_coding_tasks(id) ON DELETE CASCADE,
    status task_status DEFAULT 'pending',
    attempts_count INT DEFAULT 0,
    is_mastery_awarded BOOLEAN DEFAULT FALSE,
    completed_at TIMESTAMPTZ,
    UNIQUE(user_id, task_id)
);

-- ============================================================================
-- 12. TOKENS & WALLET TRANSACTIONS
-- ============================================================================
CREATE TABLE token_wallets (
    user_id UUID PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
    balance INT DEFAULT 0 CHECK (balance >= 0),
    lifetime_earned INT DEFAULT 0,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE token_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    amount INT NOT NULL,
    action_type TEXT NOT NULL, -- 'problem_solve_independent', 'task_mastery', 'streak_bonus', 'hint_unlock'
    reference_id UUID, -- References submission_id or session_id
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- 13. BADGES & ACHIEVEMENTS
-- ============================================================================
CREATE TABLE badges (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    tier badge_tier NOT NULL,
    icon_glyph TEXT NOT NULL,
    xp_value INT DEFAULT 50,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE user_badges (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    badge_id UUID NOT NULL REFERENCES badges(id) ON DELETE CASCADE,
    unlocked_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, badge_id)
);

-- ============================================================================
-- 14. LEADERBOARD ENTRIES (Materialized or Computed View)
-- ============================================================================
CREATE TABLE leaderboard_cache (
    user_id UUID PRIMARY KEY REFERENCES profiles(id) ON DELETE CASCADE,
    username TEXT NOT NULL,
    avatar_url TEXT,
    level INT NOT NULL,
    total_tokens INT DEFAULT 0,
    independent_rate NUMERIC(4, 1) DEFAULT 0.0,
    current_streak INT DEFAULT 0,
    rank INT,
    period TEXT DEFAULT 'global', -- 'global', 'weekly', 'monthly'
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- 15. DAILY ACTIVITY LOGS
-- ============================================================================
CREATE TABLE daily_activities (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    activity_date DATE NOT NULL DEFAULT CURRENT_DATE,
    practice_minutes INT DEFAULT 0,
    tasks_completed INT DEFAULT 0,
    problems_solved INT DEFAULT 0,
    hints_accessed INT DEFAULT 0,
    UNIQUE(user_id, activity_date)
);

-- ============================================================================
-- 16. 90-DAY CHALLENGE PROTOCOL
-- ============================================================================
CREATE TABLE challenge_90_enrollments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    start_date DATE NOT NULL DEFAULT CURRENT_DATE,
    target_end_date DATE NOT NULL DEFAULT (CURRENT_DATE + INTERVAL '90 days'),
    status challenge_status DEFAULT 'active',
    active_days_count INT DEFAULT 1,
    tasks_completed_count INT DEFAULT 0,
    independent_solves_count INT DEFAULT 0,
    capstone_passed BOOLEAN DEFAULT FALSE,
    certificate_eligible BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- 17. CERTIFICATES & CRYPTOGRAPHIC VERIFICATION
-- ============================================================================
CREATE TABLE certificates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    certificate_number TEXT UNIQUE NOT NULL, -- e.g. ALTA-2026-90D-849201
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    enrollment_id UUID REFERENCES challenge_90_enrollments(id) ON DELETE SET NULL,
    recipient_name TEXT NOT NULL,
    curriculum_title TEXT DEFAULT 'Algorithmic Logic & Thinking Architecture',
    active_days_verified INT NOT NULL,
    independent_rate_verified NUMERIC(4, 1) NOT NULL,
    verification_hash TEXT NOT NULL, -- SHA-256 digital signature
    status certificate_status DEFAULT 'issued',
    issued_at TIMESTAMPTZ DEFAULT NOW(),
    revoked_at TIMESTAMPTZ
);

-- ============================================================================
-- 17B. NEW LEARNING FLOW: SCORING SPECS, PROBLEM STATES, ROUNDS & ATTEMPTS
-- ============================================================================
-- Server-only table: fixed 40/30 checkpoints and reference solutions.
-- NO client/anon RLS policies are created (service_role / backend only).
CREATE TABLE problem_scoring_specs (
    problem_id UUID PRIMARY KEY REFERENCES coding_problems(id) ON DELETE CASCADE,
    approach_checkpoints JSONB NOT NULL DEFAULT '[]'::jsonb,
    logic_checkpoints JSONB NOT NULL DEFAULT '[]'::jsonb,
    reference_solution JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Per-user, per-problem persistent flow state
CREATE TABLE user_problem_states (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    problem_id UUID NOT NULL REFERENCES coding_problems(id) ON DELETE CASCADE,
    session_id UUID REFERENCES learning_sessions(id) ON DELETE SET NULL,
    chat_summary TEXT NOT NULL DEFAULT '',
    weak_points JSONB NOT NULL DEFAULT '[]'::jsonb,
    current_round_number INT NOT NULL DEFAULT 0,
    failed_rounds_count INT NOT NULL DEFAULT 0,
    is_problem_unlocked BOOLEAN NOT NULL DEFAULT FALSE,
    is_solution_unlocked BOOLEAN NOT NULL DEFAULT FALSE,
    walkthrough_available BOOLEAN NOT NULL DEFAULT FALSE,
    best_score INT NOT NULL DEFAULT 0 CHECK (best_score BETWEEN 0 AND 100),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, problem_id)
);

-- Practice Rounds: exactly 4 non-repeated related questions per round
CREATE TABLE practice_rounds (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    problem_id UUID NOT NULL REFERENCES coding_problems(id) ON DELETE CASCADE,
    session_id UUID REFERENCES learning_sessions(id) ON DELETE SET NULL,
    round_number INT NOT NULL,
    source_weak_points JSONB NOT NULL DEFAULT '[]'::jsonb,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'passed', 'superseded')),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    passed_at TIMESTAMPTZ,
    UNIQUE(user_id, problem_id, round_number)
);

ALTER TABLE generated_coding_tasks
    ADD COLUMN IF NOT EXISTS round_id UUID REFERENCES practice_rounds(id) ON DELETE CASCADE,
    ADD COLUMN IF NOT EXISTS concept_signature TEXT NOT NULL DEFAULT '';

-- Original problem scoring attempts (40 approach + 30 logic + 30 tests = 100)
CREATE TABLE problem_attempts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    problem_id UUID NOT NULL REFERENCES coding_problems(id) ON DELETE CASCADE,
    session_id UUID REFERENCES learning_sessions(id) ON DELETE SET NULL,
    round_number INT NOT NULL DEFAULT 1,
    submission_id UUID REFERENCES code_submissions(id) ON DELETE SET NULL,
    code TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'python',
    approach_score INT NOT NULL DEFAULT 0 CHECK (approach_score BETWEEN 0 AND 40),
    logic_score INT NOT NULL DEFAULT 0 CHECK (logic_score BETWEEN 0 AND 30),
    tests_score INT NOT NULL DEFAULT 0 CHECK (tests_score BETWEEN 0 AND 30),
    total_score INT NOT NULL DEFAULT 0 CHECK (total_score BETWEEN 0 AND 100),
    tests_passed INT NOT NULL DEFAULT 0,
    tests_total INT NOT NULL DEFAULT 0,
    checkpoint_results JSONB NOT NULL DEFAULT '[]'::jsonb,
    detected_weak_points JSONB NOT NULL DEFAULT '[]'::jsonb,
    passed_threshold BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- 18. ROW LEVEL SECURITY (RLS) POLICIES
-- ============================================================================
ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE coding_problems ENABLE ROW LEVEL SECURITY;
ALTER TABLE problem_scoring_specs ENABLE ROW LEVEL SECURITY;
ALTER TABLE learning_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_problem_states ENABLE ROW LEVEL SECURITY;
ALTER TABLE ai_conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE skill_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE skill_assessments ENABLE ROW LEVEL SECURITY;
ALTER TABLE practice_rounds ENABLE ROW LEVEL SECURITY;
ALTER TABLE generated_coding_tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE task_dependencies ENABLE ROW LEVEL SECURITY;
ALTER TABLE code_submissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE test_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE hint_usages ENABLE ROW LEVEL SECURITY;
ALTER TABLE learning_progress ENABLE ROW LEVEL SECURITY;
ALTER TABLE token_wallets ENABLE ROW LEVEL SECURITY;
ALTER TABLE token_transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE badges ENABLE ROW LEVEL SECURITY;
ALTER TABLE user_badges ENABLE ROW LEVEL SECURITY;
ALTER TABLE leaderboard_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE daily_activities ENABLE ROW LEVEL SECURITY;
ALTER TABLE challenge_90_enrollments ENABLE ROW LEVEL SECURITY;
ALTER TABLE certificates ENABLE ROW LEVEL SECURITY;

-- Profiles: Public read, user can update only own profile
CREATE POLICY "Public profiles are viewable by everyone" ON profiles FOR SELECT USING (true);
CREATE POLICY "Users can update own profile" ON profiles FOR UPDATE USING (auth.uid() = id);

-- Note: coding_problems (hidden_test_cases) and problem_scoring_specs
-- (reference_solution & checkpoints) have NO public SELECT policy;
-- serve public problem fields strictly through the backend API (service_role).

-- Learning Sessions, Problem States, Rounds & Attempts: user owns rows
CREATE POLICY "Users view own learning sessions" ON learning_sessions FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users create own learning sessions" ON learning_sessions FOR INSERT WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Users view own problem states" ON user_problem_states FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users view own practice rounds" ON practice_rounds FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users view own problem attempts" ON problem_attempts FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users view own AI conversations" ON ai_conversations FOR SELECT USING (
    EXISTS (SELECT 1 FROM learning_sessions WHERE learning_sessions.id = ai_conversations.session_id AND learning_sessions.user_id = auth.uid())
);
CREATE POLICY "Users view own learning progress" ON learning_progress FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users view own hint usages" ON hint_usages FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users view own skill profiles" ON skill_profiles FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users view own skill assessments" ON skill_assessments FOR SELECT USING (auth.uid() = user_id);

-- Code Submissions: Users can view and insert own submissions
CREATE POLICY "Users view own submissions" ON code_submissions FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users insert own submissions" ON code_submissions FOR INSERT WITH CHECK (auth.uid() = user_id);
CREATE POLICY "Users view own public test results" ON test_results FOR SELECT USING (
    is_hidden = FALSE AND EXISTS (
        SELECT 1 FROM code_submissions WHERE code_submissions.id = test_results.submission_id AND code_submissions.user_id = auth.uid()
    )
);

-- Tokens, Badges, Leaderboard, Activity, 90-Day Challenge
CREATE POLICY "Users view own token wallet" ON token_wallets FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users view own token transactions" ON token_transactions FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Badges catalog is publicly viewable" ON badges FOR SELECT USING (true);
CREATE POLICY "Users view own badges" ON user_badges FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Leaderboard is publicly viewable" ON leaderboard_cache FOR SELECT USING (true);
CREATE POLICY "Users view own daily activities" ON daily_activities FOR SELECT USING (auth.uid() = user_id);
CREATE POLICY "Users view own challenge enrollment" ON challenge_90_enrollments FOR SELECT USING (auth.uid() = user_id);

-- Certificates: Public read for verification by certificate number
CREATE POLICY "Certificates are publicly verifiable" ON certificates FOR SELECT USING (true);

-- ============================================================================
-- 19. AUTO-SIGNUP TRIGGER (Supabase Auth -> profiles, wallet, 90-day challenge)
-- ============================================================================
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
    base_username TEXT;
BEGIN
    base_username := LOWER(REGEXP_REPLACE(SPLIT_PART(COALESCE(NEW.email, NEW.id::text), '@', 1), '[^a-z0-9_]', '_', 'g'));

    INSERT INTO public.profiles (id, username, full_name, preferred_language)
    VALUES (
        NEW.id,
        base_username || '_' || SUBSTRING(REPLACE(NEW.id::text, '-', ''), 1, 6),
        COALESCE(NEW.raw_user_meta_data->>'full_name', base_username),
        COALESCE(NEW.raw_user_meta_data->>'preferred_language', 'python')
    )
    ON CONFLICT (id) DO NOTHING;

    INSERT INTO public.token_wallets (user_id, balance, lifetime_earned)
    VALUES (NEW.id, 0, 0)
    ON CONFLICT (user_id) DO NOTHING;

    INSERT INTO public.challenge_90_enrollments (user_id)
    SELECT NEW.id
    WHERE NOT EXISTS (SELECT 1 FROM public.challenge_90_enrollments WHERE user_id = NEW.id);

    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

-- ============================================================================
-- 20. SERVICE ROLE GRANTS (Backend access only; anon/users remain RLS-locked)
-- ============================================================================
GRANT USAGE ON SCHEMA public TO service_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO service_role;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO service_role;
