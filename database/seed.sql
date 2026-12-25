-- ============================================================================
-- ALTA DATABASE SEED (Supabase / PostgreSQL)
-- Run this AFTER database/schema.sql inside Supabase SQL Editor.
-- Idempotent: safe to run multiple times without creating duplicates.
-- ============================================================================

-- 1. Starter Coding Problems (public + hidden test cases)
INSERT INTO public.coding_problems
    (slug, title, description, category, difficulty, starter_code, public_test_cases, hidden_test_cases, constraints, is_active)
VALUES
    (
        'two-sum',
        'Two Sum',
        'Given an array of integers nums and an integer target, return indices of the two numbers such that they add up to target. You may not use the same element twice.',
        'hash_maps',
        'foundational',
        '{"python": "def two_sum(nums, target):\n    # Build your own logic here\n    pass\n", "javascript": "function twoSum(nums, target) {\n  // Build your own logic here\n}\n"}'::jsonb,
        '[{"input": "nums=[2, 7, 11, 15], target=9", "expected": "[0, 1]"}, {"input": "nums=[3, 2, 4], target=6", "expected": "[1, 2]"}]'::jsonb,
        '[{"input": "nums=[3, 3], target=6", "expected": "[0, 1]"}, {"input": "nums=[-1, -2, -3, -4, -5], target=-8", "expected": "[2, 4]"}]'::jsonb,
        ARRAY['2 <= nums.length <= 10^4', 'Only one valid answer exists'],
        TRUE
    ),
    (
        'valid-palindrome',
        'Valid Palindrome',
        'Given a string s, return true if it is a palindrome after converting all uppercase letters into lowercase and removing non-alphanumeric characters.',
        'two_pointers',
        'introductory',
        '{"python": "def is_palindrome(s):\n    # Build your own logic here\n    pass\n", "javascript": "function isPalindrome(s) {\n  // Build your own logic here\n}\n"}'::jsonb,
        '[{"input": "s=''A man, a plan, a canal: Panama''", "expected": "true"}, {"input": "s=''race a car''", "expected": "false"}]'::jsonb,
        '[{"input": "s='' ''", "expected": "true"}, {"input": "s=''0P''", "expected": "false"}]'::jsonb,
        ARRAY['1 <= s.length <= 2 * 10^5'],
        TRUE
    ),
    (
        'best-time-to-buy-sell-stock',
        'Best Time to Buy and Sell Stock',
        'Given an array prices where prices[i] is the stock price on day i, maximize profit by choosing one day to buy and a future day to sell.',
        'arrays',
        'foundational',
        '{"python": "def max_profit(prices):\n    # Build your own logic here\n    pass\n", "javascript": "function maxProfit(prices) {\n  // Build your own logic here\n}\n"}'::jsonb,
        '[{"input": "prices=[7, 1, 5, 3, 6, 4]", "expected": "5"}, {"input": "prices=[7, 6, 4, 3, 1]", "expected": "0"}]'::jsonb,
        '[{"input": "prices=[2, 4, 1]", "expected": "2"}, {"input": "prices=[1, 2]", "expected": "1"}]'::jsonb,
        ARRAY['1 <= prices.length <= 10^5', '0 <= prices[i] <= 10^4'],
        TRUE
    )
ON CONFLICT (slug) DO NOTHING;

-- 2. Server-only Scoring Specs (fixed 40/30 checkpoints + reference solutions)
INSERT INTO public.problem_scoring_specs (problem_id, approach_checkpoints, logic_checkpoints, reference_solution)
SELECT
    id,
    '[{"id": "ts_app_1", "weight": 20, "label": "Selects a valid pair-search strategy (hash map, sort + two pointers, or valid nested pair search)"}, {"id": "ts_app_2", "weight": 20, "label": "Tracks original array indices accurately while checking candidate pairs"}]'::jsonb,
    '[{"id": "ts_log_1", "weight": 15, "label": "Prevents using the same element index twice (handles duplicates like [3, 3] correctly)"}, {"id": "ts_log_2", "weight": 15, "label": "Handles negative numbers/zeroes and returns the valid index pair (or empty when none exists)"}]'::jsonb,
    '{"python": "def two_sum(nums, target):\n    seen = {}\n    for i, val in enumerate(nums):\n        diff = target - val\n        if diff in seen:\n            return [seen[diff], i]\n        seen[val] = i\n    return []\n", "javascript": "function twoSum(nums, target) {\n  const seen = new Map();\n  for (let i = 0; i < nums.length; i++) {\n    const diff = target - nums[i];\n    if (seen.has(diff)) return [seen.get(diff), i];\n    seen.set(nums[i], i);\n  }\n  return [];\n}\n"}'::jsonb
FROM public.coding_problems WHERE slug = 'two-sum'
ON CONFLICT (problem_id) DO UPDATE SET
    approach_checkpoints = EXCLUDED.approach_checkpoints,
    logic_checkpoints = EXCLUDED.logic_checkpoints,
    reference_solution = EXCLUDED.reference_solution,
    updated_at = NOW();

INSERT INTO public.problem_scoring_specs (problem_id, approach_checkpoints, logic_checkpoints, reference_solution)
SELECT
    id,
    '[{"id": "vp_app_1", "weight": 20, "label": "Uses a valid palindrome comparison strategy (two pointers, filtered reverse comparison, or stack)"}, {"id": "vp_app_2", "weight": 20, "label": "Normalizes text by keeping only alphanumeric characters and ignoring letter case"}]'::jsonb,
    '[{"id": "vp_log_1", "weight": 15, "label": "Compares characters symmetrically from start/end without skipping valid alphanumeric characters"}, {"id": "vp_log_2", "weight": 15, "label": "Handles edge cases like empty/punctuation-only strings and mixed digits/letters"}]'::jsonb,
    '{"python": "def is_palindrome(s):\n    left, right = 0, len(s) - 1\n    while left < right:\n        while left < right and not s[left].isalnum():\n            left += 1\n        while left < right and not s[right].isalnum():\n            right -= 1\n        if s[left].lower() != s[right].lower():\n            return False\n        left += 1\n        right -= 1\n    return True\n", "javascript": "function isPalindrome(s) {\n  let l = 0, r = s.length - 1;\n  const isAlnum = (ch) => /[a-z0-9]/i.test(ch);\n  while (l < r) {\n    while (l < r && !isAlnum(s[l])) l++;\n    while (l < r && !isAlnum(s[r])) r--;\n    if (s[l].toLowerCase() !== s[r].toLowerCase()) return false;\n    l++; r--;\n  }\n  return true;\n}\n"}'::jsonb
FROM public.coding_problems WHERE slug = 'valid-palindrome'
ON CONFLICT (problem_id) DO UPDATE SET
    approach_checkpoints = EXCLUDED.approach_checkpoints,
    logic_checkpoints = EXCLUDED.logic_checkpoints,
    reference_solution = EXCLUDED.reference_solution,
    updated_at = NOW();

INSERT INTO public.problem_scoring_specs (problem_id, approach_checkpoints, logic_checkpoints, reference_solution)
SELECT
    id,
    '[{"id": "bs_app_1", "weight": 20, "label": "Uses a valid buy-before-sell optimization strategy (single-pass min tracker, DP state, or equivalent)"}, {"id": "bs_app_2", "weight": 20, "label": "Enforces chronological constraint: buy day strictly precedes sell day"}]'::jsonb,
    '[{"id": "bs_log_1", "weight": 15, "label": "Updates minimum price and maximum profit cleanly across all days"}, {"id": "bs_log_2", "weight": 15, "label": "Handles strictly decreasing prices, single-element arrays, and returns 0 when no profit is possible"}]'::jsonb,
    '{"python": "def max_profit(prices):\n    min_price = float(''inf'')\n    best = 0\n    for p in prices:\n        if p < min_price:\n            min_price = p\n        elif p - min_price > best:\n            best = p - min_price\n    return best\n", "javascript": "function maxProfit(prices) {\n  let minPrice = Infinity, best = 0;\n  for (const p of prices) {\n    if (p < minPrice) minPrice = p;\n    else if (p - minPrice > best) best = p - minPrice;\n  }\n  return best;\n}\n"}'::jsonb
FROM public.coding_problems WHERE slug = 'best-time-to-buy-sell-stock'
ON CONFLICT (problem_id) DO UPDATE SET
    approach_checkpoints = EXCLUDED.approach_checkpoints,
    logic_checkpoints = EXCLUDED.logic_checkpoints,
    reference_solution = EXCLUDED.reference_solution,
    updated_at = NOW();

-- 3. Starter Badges
INSERT INTO public.badges (code, title, description, tier, icon_glyph, xp_value)
VALUES
    ('first_solve', 'First Breakthrough', 'Solved your first problem on ALTA.', 'common', 'zap', 50),
    ('hint_free_hero', 'Hint-Free Hero', 'Solved a problem independently with 0 hints.', 'rare', 'shield', 100),
    ('streak_7', '7-Day Thinker', 'Maintained a 7-day learning streak.', 'rare', 'flame', 120),
    ('challenge_90_achiever', '90-Day Achiever', 'Completed the 90-Day ALTA Logic Challenge.', 'legendary', 'award', 500)
ON CONFLICT (code) DO NOTHING;
