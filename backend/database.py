"""
ALTA Backend - Local SQLite Database
Mirrors database/schema.sql (including fixed server-only checkpoints,
reference solutions, per-user problem states, practice rounds, and attempts).
"""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
import sqlite3
import uuid

from config import settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(settings.DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session():
    """Context manager that commits on success and rolls back on errors."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Creates all tables (idempotent) and seeds problems, scoring specs, and badges."""
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'student',
                preferred_language TEXT NOT NULL DEFAULT 'python',
                level INTEGER NOT NULL DEFAULT 1,
                current_xp INTEGER NOT NULL DEFAULT 0,
                current_streak INTEGER NOT NULL DEFAULT 0,
                longest_streak INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS coding_problems (
                id TEXT PRIMARY KEY,
                slug TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                category TEXT NOT NULL,
                difficulty TEXT NOT NULL,
                starter_code TEXT NOT NULL,
                public_test_cases TEXT NOT NULL,
                hidden_test_cases TEXT NOT NULL,
                constraints TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            );

            -- Server-only: fixed scoring checkpoints + reference solutions.
            -- NEVER returned directly by problem, hint, or offline endpoints.
            CREATE TABLE IF NOT EXISTS problem_scoring_specs (
                problem_id TEXT PRIMARY KEY,
                approach_checkpoints TEXT NOT NULL,
                logic_checkpoints TEXT NOT NULL,
                reference_solution TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (problem_id) REFERENCES coding_problems(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS learning_sessions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                problem_id TEXT NOT NULL,
                initial_level TEXT NOT NULL DEFAULT 'beginner',
                detected_weakness_summary TEXT,
                is_problem_unlocked INTEGER NOT NULL DEFAULT 0,
                started_at TEXT NOT NULL,
                completed_at TEXT,
                FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE,
                FOREIGN KEY (problem_id) REFERENCES coding_problems(id) ON DELETE CASCADE
            );

            -- Per-user, per-problem persistent flow state
            CREATE TABLE IF NOT EXISTS user_problem_states (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                problem_id TEXT NOT NULL,
                session_id TEXT,
                chat_summary TEXT NOT NULL DEFAULT '',
                weak_points TEXT NOT NULL DEFAULT '[]',
                current_round_number INTEGER NOT NULL DEFAULT 0,
                failed_rounds_count INTEGER NOT NULL DEFAULT 0,
                is_problem_unlocked INTEGER NOT NULL DEFAULT 0,
                is_solution_unlocked INTEGER NOT NULL DEFAULT 0,
                walkthrough_available INTEGER NOT NULL DEFAULT 0,
                best_score INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                UNIQUE(user_id, problem_id),
                FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE,
                FOREIGN KEY (problem_id) REFERENCES coding_problems(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS ai_conversations (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                sender TEXT NOT NULL,
                message_content TEXT NOT NULL,
                diagnostic_step INTEGER NOT NULL DEFAULT 1,
                detected_cognitive_gap TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES learning_sessions(id) ON DELETE CASCADE
            );

            -- Each Practice Round holds exactly 4 non-repeated related questions
            CREATE TABLE IF NOT EXISTS practice_rounds (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                problem_id TEXT NOT NULL,
                session_id TEXT,
                round_number INTEGER NOT NULL,
                source_weak_points TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL,
                passed_at TEXT,
                UNIQUE(user_id, problem_id, round_number),
                FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE,
                FOREIGN KEY (problem_id) REFERENCES coding_problems(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS generated_coding_tasks (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                round_id TEXT,
                title TEXT NOT NULL,
                concept_signature TEXT NOT NULL DEFAULT '',
                target_skill TEXT NOT NULL,
                difficulty TEXT NOT NULL,
                task_description TEXT NOT NULL,
                starter_code TEXT NOT NULL,
                public_test_cases TEXT NOT NULL,
                hidden_test_cases TEXT NOT NULL,
                is_mandatory INTEGER NOT NULL DEFAULT 1,
                validation_status TEXT NOT NULL DEFAULT 'verified',
                order_index INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES learning_sessions(id) ON DELETE CASCADE,
                FOREIGN KEY (round_id) REFERENCES practice_rounds(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS learning_progress (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                session_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                attempts_count INTEGER NOT NULL DEFAULT 0,
                completed_at TEXT,
                UNIQUE(user_id, task_id),
                FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE,
                FOREIGN KEY (session_id) REFERENCES learning_sessions(id) ON DELETE CASCADE,
                FOREIGN KEY (task_id) REFERENCES generated_coding_tasks(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS code_submissions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                session_id TEXT,
                task_id TEXT,
                problem_id TEXT,
                code TEXT NOT NULL,
                language TEXT NOT NULL,
                verdict TEXT NOT NULL,
                execution_time_ms INTEGER,
                memory_used_kb INTEGER,
                hints_used_count INTEGER NOT NULL DEFAULT 0,
                execution_mode TEXT NOT NULL DEFAULT 'simulated',
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE
            );

            -- Original problem scoring attempts (40/30/30 breakdown)
            CREATE TABLE IF NOT EXISTS problem_attempts (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                problem_id TEXT NOT NULL,
                session_id TEXT,
                round_number INTEGER NOT NULL DEFAULT 1,
                submission_id TEXT,
                code TEXT NOT NULL,
                language TEXT NOT NULL,
                approach_score INTEGER NOT NULL DEFAULT 0,
                logic_score INTEGER NOT NULL DEFAULT 0,
                tests_score INTEGER NOT NULL DEFAULT 0,
                total_score INTEGER NOT NULL DEFAULT 0,
                tests_passed INTEGER NOT NULL DEFAULT 0,
                tests_total INTEGER NOT NULL DEFAULT 0,
                checkpoint_results TEXT NOT NULL DEFAULT '[]',
                detected_weak_points TEXT NOT NULL DEFAULT '[]',
                passed_threshold INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE,
                FOREIGN KEY (problem_id) REFERENCES coding_problems(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS hint_usages (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                session_id TEXT,
                problem_id TEXT,
                stage INTEGER NOT NULL,
                hint_type TEXT NOT NULL,
                hint_content TEXT NOT NULL,
                unlocked_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS token_wallets (
                user_id TEXT PRIMARY KEY,
                balance INTEGER NOT NULL DEFAULT 0 CHECK (balance >= 0),
                lifetime_earned INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS token_transactions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                amount INTEGER NOT NULL,
                action_type TEXT NOT NULL,
                reference_id TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS badges (
                id TEXT PRIMARY KEY,
                code TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL,
                tier TEXT NOT NULL,
                icon_glyph TEXT NOT NULL,
                xp_value INTEGER NOT NULL DEFAULT 50
            );

            CREATE TABLE IF NOT EXISTS user_badges (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                badge_id TEXT NOT NULL,
                unlocked_at TEXT NOT NULL,
                UNIQUE(user_id, badge_id),
                FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE,
                FOREIGN KEY (badge_id) REFERENCES badges(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS daily_activities (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                activity_date TEXT NOT NULL,
                practice_minutes INTEGER NOT NULL DEFAULT 0,
                tasks_completed INTEGER NOT NULL DEFAULT 0,
                problems_solved INTEGER NOT NULL DEFAULT 0,
                hints_accessed INTEGER NOT NULL DEFAULT 0,
                UNIQUE(user_id, activity_date),
                FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS challenge_90_enrollments (
                id TEXT PRIMARY KEY,
                user_id TEXT UNIQUE NOT NULL,
                start_date TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                active_days_count INTEGER NOT NULL DEFAULT 1,
                tasks_completed_count INTEGER NOT NULL DEFAULT 0,
                independent_solves_count INTEGER NOT NULL DEFAULT 0,
                capstone_passed INTEGER NOT NULL DEFAULT 0,
                certificate_eligible INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS certificates (
                id TEXT PRIMARY KEY,
                certificate_number TEXT UNIQUE NOT NULL,
                user_id TEXT NOT NULL,
                recipient_name TEXT NOT NULL,
                curriculum_title TEXT NOT NULL,
                active_days_verified INTEGER NOT NULL,
                independent_rate_verified REAL NOT NULL,
                verification_hash TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'issued',
                issued_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES profiles(id) ON DELETE CASCADE
            );
            """
        )

        # Safe column migrations for pre-existing local alta.db files
        _ensure_column(conn, "generated_coding_tasks", "round_id", "TEXT")
        _ensure_column(conn, "generated_coding_tasks", "concept_signature", "TEXT NOT NULL DEFAULT ''")

        _seed_problems(conn)
        _seed_scoring_specs(conn)
        _seed_badges(conn)


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _seed_problems(conn: sqlite3.Connection) -> None:
    now = utc_now_iso()
    problems = [
        (
            "prob-two-sum",
            "two-sum",
            "Two Sum",
            "Given an array of integers nums and an integer target, return indices of the two numbers such that they add up to target. You may not use the same element twice.",
            "hash_maps",
            "foundational",
            json.dumps({
                "python": "def two_sum(nums, target):\n    # Build your own logic here\n    pass\n",
                "javascript": "function twoSum(nums, target) {\n  // Build your own logic here\n}\n",
            }),
            json.dumps([
                {"input": "nums=[2, 7, 11, 15], target=9", "expected": "[0, 1]"},
                {"input": "nums=[3, 2, 4], target=6", "expected": "[1, 2]"},
            ]),
            json.dumps([
                {"input": "nums=[3, 3], target=6", "expected": "[0, 1]"},
                {"input": "nums=[-1, -2, -3, -4, -5], target=-8", "expected": "[2, 4]"},
            ]),
            json.dumps(["2 <= nums.length <= 10^4", "Only one valid answer exists"]),
            1,
            now,
        ),
        (
            "prob-valid-palindrome",
            "valid-palindrome",
            "Valid Palindrome",
            "Given a string s, return true if it is a palindrome after converting all uppercase letters into lowercase and removing non-alphanumeric characters.",
            "two_pointers",
            "introductory",
            json.dumps({
                "python": "def is_palindrome(s):\n    # Build your own logic here\n    pass\n",
                "javascript": "function isPalindrome(s) {\n  // Build your own logic here\n}\n",
            }),
            json.dumps([
                {"input": "s='A man, a plan, a canal: Panama'", "expected": "true"},
                {"input": "s='race a car'", "expected": "false"},
            ]),
            json.dumps([
                {"input": "s=' '", "expected": "true"},
                {"input": "s='0P'", "expected": "false"},
            ]),
            json.dumps(["1 <= s.length <= 2 * 10^5"]),
            1,
            now,
        ),
        (
            "prob-buy-sell-stock",
            "best-time-to-buy-sell-stock",
            "Best Time to Buy and Sell Stock",
            "Given an array prices where prices[i] is the stock price on day i, maximize profit by choosing one day to buy and a future day to sell.",
            "arrays",
            "foundational",
            json.dumps({
                "python": "def max_profit(prices):\n    # Build your own logic here\n    pass\n",
                "javascript": "function maxProfit(prices) {\n  // Build your own logic here\n}\n",
            }),
            json.dumps([
                {"input": "prices=[7, 1, 5, 3, 6, 4]", "expected": "5"},
                {"input": "prices=[7, 6, 4, 3, 1]", "expected": "0"},
            ]),
            json.dumps([
                {"input": "prices=[2, 4, 1]", "expected": "2"},
                {"input": "prices=[1, 2]", "expected": "1"},
            ]),
            json.dumps(["1 <= prices.length <= 10^5", "0 <= prices[i] <= 10^4"]),
            1,
            now,
        ),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO coding_problems
        (id, slug, title, description, category, difficulty, starter_code,
         public_test_cases, hidden_test_cases, constraints, is_active, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        problems,
    )


def _seed_scoring_specs(conn: sqlite3.Connection) -> None:
    """
    Fixed server-side checkpoints (Approach = 40 pts, Logic & Edge Cases = 30 pts)
    plus reference solutions. Checkpoints explicitly accept ANY valid approach.
    """
    now = utc_now_iso()
    specs = [
        (
            "prob-two-sum",
            json.dumps([
                {
                    "id": "ts_app_1",
                    "weight": 20,
                    "label": "Selects a valid pair-search strategy (e.g., hash map, sort + two pointers, or valid nested pair search)",
                },
                {
                    "id": "ts_app_2",
                    "weight": 20,
                    "label": "Tracks original array indices accurately while checking candidate pairs",
                },
            ]),
            json.dumps([
                {
                    "id": "ts_log_1",
                    "weight": 15,
                    "label": "Prevents using the same element index twice (handles duplicates like [3, 3] correctly)",
                },
                {
                    "id": "ts_log_2",
                    "weight": 15,
                    "label": "Handles negative numbers/zeroes and returns the valid index pair (or empty when none exists)",
                },
            ]),
            json.dumps({
                "python": "def two_sum(nums, target):\n    seen = {}\n    for i, val in enumerate(nums):\n        diff = target - val\n        if diff in seen:\n            return [seen[diff], i]\n        seen[val] = i\n    return []\n",
                "javascript": "function twoSum(nums, target) {\n  const seen = new Map();\n  for (let i = 0; i < nums.length; i++) {\n    const diff = target - nums[i];\n    if (seen.has(diff)) return [seen.get(diff), i];\n    seen.set(nums[i], i);\n  }\n  return [];\n}\n",
            }),
            now,
        ),
        (
            "prob-valid-palindrome",
            json.dumps([
                {
                    "id": "vp_app_1",
                    "weight": 20,
                    "label": "Uses a valid palindrome comparison strategy (two pointers, filtered reverse comparison, or stack)",
                },
                {
                    "id": "vp_app_2",
                    "weight": 20,
                    "label": "Normalizes text by keeping only alphanumeric characters and ignoring letter case",
                },
            ]),
            json.dumps([
                {
                    "id": "vp_log_1",
                    "weight": 15,
                    "label": "Compares characters symmetrically from start/end without skipping valid alphanumeric characters",
                },
                {
                    "id": "vp_log_2",
                    "weight": 15,
                    "label": "Handles edge cases like empty/punctuation-only strings and mixed digits/letters (e.g. '0P')",
                },
            ]),
            json.dumps({
                "python": "def is_palindrome(s):\n    left, right = 0, len(s) - 1\n    while left < right:\n        while left < right and not s[left].isalnum():\n            left += 1\n        while left < right and not s[right].isalnum():\n            right -= 1\n        if s[left].lower() != s[right].lower():\n            return False\n        left += 1\n        right -= 1\n    return True\n",
                "javascript": "function isPalindrome(s) {\n  let l = 0, r = s.length - 1;\n  const isAlnum = (ch) => /[a-z0-9]/i.test(ch);\n  while (l < r) {\n    while (l < r && !isAlnum(s[l])) l++;\n    while (l < r && !isAlnum(s[r])) r--;\n    if (s[l].toLowerCase() !== s[r].toLowerCase()) return false;\n    l++; r--;\n  }\n  return true;\n}\n",
            }),
            now,
        ),
        (
            "prob-buy-sell-stock",
            json.dumps([
                {
                    "id": "bs_app_1",
                    "weight": 20,
                    "label": "Uses a valid buy-before-sell optimization strategy (single-pass min tracker, DP state, or equivalent)",
                },
                {
                    "id": "bs_app_2",
                    "weight": 20,
                    "label": "Enforces chronological constraint: buy day strictly precedes sell day",
                },
            ]),
            json.dumps([
                {
                    "id": "bs_log_1",
                    "weight": 15,
                    "label": "Updates minimum price and maximum profit cleanly across all days",
                },
                {
                    "id": "bs_log_2",
                    "weight": 15,
                    "label": "Handles strictly decreasing prices, single-element arrays, and returns 0 when no profit is possible",
                },
            ]),
            json.dumps({
                "python": "def max_profit(prices):\n    min_price = float('inf')\n    best = 0\n    for p in prices:\n        if p < min_price:\n            min_price = p\n        elif p - min_price > best:\n            best = p - min_price\n    return best\n",
                "javascript": "function maxProfit(prices) {\n  let minPrice = Infinity, best = 0;\n  for (const p of prices) {\n    if (p < minPrice) minPrice = p;\n    else if (p - minPrice > best) best = p - minPrice;\n  }\n  return best;\n}\n",
            }),
            now,
        ),
    ]
    conn.executemany(
        """
        INSERT OR REPLACE INTO problem_scoring_specs
        (problem_id, approach_checkpoints, logic_checkpoints, reference_solution, updated_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        specs,
    )


def _seed_badges(conn: sqlite3.Connection) -> None:
    badges = [
        ("badge-first-solve", "first_solve", "First Breakthrough", "Solved your first problem on ALTA.", "common", "zap", 50),
        ("badge-hint-free", "hint_free_hero", "Hint-Free Hero", "Solved a problem independently with 0 hints.", "rare", "shield", 100),
        ("badge-streak-7", "streak_7", "7-Day Thinker", "Maintained a 7-day learning streak.", "rare", "flame", 120),
        ("badge-90-day", "challenge_90_achiever", "90-Day Achiever", "Completed the 90-Day ALTA Logic Challenge.", "legendary", "award", 500),
    ]
    conn.executemany(
        """
        INSERT OR IGNORE INTO badges (id, code, title, description, tier, icon_glyph, xp_value)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        badges,
    )
