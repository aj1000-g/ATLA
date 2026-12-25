"""
ALTA Backend - Curated DSA Problem Catalog (12 Problems)
Single source of truth for:
- Public problem metadata (starter stubs + public test cases)
- Server-only hidden test cases
- Server-only fixed 40/30 scoring checkpoints (approach-agnostic!) & reference solutions
"""

from typing import List, Dict, Any

CATALOG_PROBLEMS: List[Dict[str, Any]] = [
    {
        "id": "prob-two-sum",
        "slug": "two-sum",
        "title": "Two Sum",
        "description": "Given an array of integers nums and an integer target, return indices of the two numbers such that they add up to target. You may not use the same element twice.",
        "category": "hash_maps",
        "difficulty": "foundational",
        "starter_code": {
            "python": "def two_sum(nums, target):\n    # Build your own logic here\n    pass\n",
            "javascript": "function twoSum(nums, target) {\n  // Build your own logic here\n}\n",
        },
        "public_test_cases": [
            {"input": "nums=[2, 7, 11, 15], target=9", "expected": "[0, 1]"},
            {"input": "nums=[3, 2, 4], target=6", "expected": "[1, 2]"},
        ],
        "hidden_test_cases": [
            {"input": "nums=[3, 3], target=6", "expected": "[0, 1]"},
            {"input": "nums=[-1, -2, -3, -4, -5], target=-8", "expected": "[2, 4]"},
        ],
        "constraints": ["2 <= nums.length <= 10^4", "Only one valid answer exists"],
        "approach_checkpoints": [
            {"id": "ts_app_1", "weight": 20, "label": "Selects a valid pair-search strategy (hash map, sort + two pointers, or valid nested pair search)"},
            {"id": "ts_app_2", "weight": 20, "label": "Tracks original array indices accurately while checking candidate pairs"},
        ],
        "logic_checkpoints": [
            {"id": "ts_log_1", "weight": 15, "label": "Prevents using the same element index twice (handles duplicates like [3, 3] correctly)"},
            {"id": "ts_log_2", "weight": 15, "label": "Handles negative numbers/zeroes and returns the valid index pair (or empty when none exists)"},
        ],
        "reference_solution": {
            "python": "def two_sum(nums, target):\n    seen = {}\n    for i, val in enumerate(nums):\n        diff = target - val\n        if diff in seen:\n            return [seen[diff], i]\n        seen[val] = i\n    return []\n",
            "javascript": "function twoSum(nums, target) {\n  const seen = new Map();\n  for (let i = 0; i < nums.length; i++) {\n    const diff = target - nums[i];\n    if (seen.has(diff)) return [seen.get(diff), i];\n    seen.set(nums[i], i);\n  }\n  return [];\n}\n",
        },
    },
    {
        "id": "prob-valid-palindrome",
        "slug": "valid-palindrome",
        "title": "Valid Palindrome",
        "description": "Given a string s, return true if it is a palindrome after converting all uppercase letters into lowercase and removing non-alphanumeric characters.",
        "category": "two_pointers",
        "difficulty": "introductory",
        "starter_code": {
            "python": "def is_palindrome(s):\n    # Build your own logic here\n    pass\n",
            "javascript": "function isPalindrome(s) {\n  // Build your own logic here\n}\n",
        },
        "public_test_cases": [
            {"input": "s='A man, a plan, a canal: Panama'", "expected": "true"},
            {"input": "s='race a car'", "expected": "false"},
        ],
        "hidden_test_cases": [
            {"input": "s=' '", "expected": "true"},
            {"input": "s='0P'", "expected": "false"},
        ],
        "constraints": ["1 <= s.length <= 2 * 10^5"],
        "approach_checkpoints": [
            {"id": "vp_app_1", "weight": 20, "label": "Uses a valid palindrome comparison strategy (two pointers, filtered reverse comparison, or stack)"},
            {"id": "vp_app_2", "weight": 20, "label": "Normalizes text by keeping only alphanumeric characters and ignoring letter case"},
        ],
        "logic_checkpoints": [
            {"id": "vp_log_1", "weight": 15, "label": "Compares characters symmetrically from start/end without skipping valid alphanumeric characters"},
            {"id": "vp_log_2", "weight": 15, "label": "Handles edge cases like empty/punctuation-only strings and mixed digits/letters"},
        ],
        "reference_solution": {
            "python": "def is_palindrome(s):\n    left, right = 0, len(s) - 1\n    while left < right:\n        while left < right and not s[left].isalnum():\n            left += 1\n        while left < right and not s[right].isalnum():\n            right -= 1\n        if s[left].lower() != s[right].lower():\n            return False\n        left += 1\n        right -= 1\n    return True\n",
            "javascript": "function isPalindrome(s) {\n  let l = 0, r = s.length - 1;\n  const isAlnum = (ch) => /[a-z0-9]/i.test(ch);\n  while (l < r) {\n    while (l < r && !isAlnum(s[l])) l++;\n    while (l < r && !isAlnum(s[r])) r--;\n    if (s[l].toLowerCase() !== s[r].toLowerCase()) return false;\n    l++; r--;\n  }\n  return true;\n}\n",
        },
    },
    {
        "id": "prob-buy-sell-stock",
        "slug": "best-time-to-buy-sell-stock",
        "title": "Best Time to Buy and Sell Stock",
        "description": "Given an array prices where prices[i] is the stock price on day i, maximize profit by choosing one day to buy and a future day to sell.",
        "category": "arrays",
        "difficulty": "foundational",
        "starter_code": {
            "python": "def max_profit(prices):\n    # Build your own logic here\n    pass\n",
            "javascript": "function maxProfit(prices) {\n  // Build your own logic here\n}\n",
        },
        "public_test_cases": [
            {"input": "prices=[7, 1, 5, 3, 6, 4]", "expected": "5"},
            {"input": "prices=[7, 6, 4, 3, 1]", "expected": "0"},
        ],
        "hidden_test_cases": [
            {"input": "prices=[2, 4, 1]", "expected": "2"},
            {"input": "prices=[1, 2]", "expected": "1"},
        ],
        "constraints": ["1 <= prices.length <= 10^5", "0 <= prices[i] <= 10^4"],
        "approach_checkpoints": [
            {"id": "bs_app_1", "weight": 20, "label": "Uses a valid buy-before-sell optimization strategy (single-pass min tracker, DP state, or equivalent)"},
            {"id": "bs_app_2", "weight": 20, "label": "Enforces chronological constraint: buy day strictly precedes sell day"},
        ],
        "logic_checkpoints": [
            {"id": "bs_log_1", "weight": 15, "label": "Updates minimum price and maximum profit cleanly across all days"},
            {"id": "bs_log_2", "weight": 15, "label": "Handles strictly decreasing prices, single-element arrays, and returns 0 when no profit is possible"},
        ],
        "reference_solution": {
            "python": "def max_profit(prices):\n    min_price = float('inf')\n    best = 0\n    for p in prices:\n        if p < min_price:\n            min_price = p\n        elif p - min_price > best:\n            best = p - min_price\n    return best\n",
            "javascript": "function maxProfit(prices) {\n  let minPrice = Infinity, best = 0;\n  for (const p of prices) {\n    if (p < minPrice) minPrice = p;\n    else if (p - minPrice > best) best = p - minPrice;\n  }\n  return best;\n}\n",
        },
    },
    {
        "id": "prob-contains-duplicate",
        "slug": "contains-duplicate",
        "title": "Contains Duplicate",
        "description": "Given an integer array nums, return true if any value appears at least twice in the array, and return false if every element is distinct.",
        "category": "hash_maps",
        "difficulty": "introductory",
        "starter_code": {
            "python": "def contains_duplicate(nums):\n    # Build your own logic here\n    pass\n",
            "javascript": "function containsDuplicate(nums) {\n  // Build your own logic here\n}\n",
        },
        "public_test_cases": [
            {"input": "nums=[1, 2, 3, 1]", "expected": "true"},
            {"input": "nums=[1, 2, 3, 4]", "expected": "false"},
        ],
        "hidden_test_cases": [
            {"input": "nums=[]", "expected": "false"},
            {"input": "nums=[0, -1, 5, -1]", "expected": "true"},
        ],
        "constraints": ["0 <= nums.length <= 10^5"],
        "approach_checkpoints": [
            {"id": "cd_app_1", "weight": 20, "label": "Uses a valid duplicate-detection strategy (set/hash map, sorting adjacent check, or pair comparison)"},
            {"id": "cd_app_2", "weight": 20, "label": "Correctly tracks whether an element has been seen before"},
        ],
        "logic_checkpoints": [
            {"id": "cd_log_1", "weight": 15, "label": "Returns boolean true immediately on finding a duplicate, false only after full check"},
            {"id": "cd_log_2", "weight": 15, "label": "Handles empty arrays, single-element arrays, zeroes, and negative integers"},
        ],
        "reference_solution": {
            "python": "def contains_duplicate(nums):\n    seen = set()\n    for n in nums:\n        if n in seen:\n            return True\n        seen.add(n)\n    return False\n",
            "javascript": "function containsDuplicate(nums) {\n  const seen = new Set();\n  for (const n of nums) {\n    if (seen.has(n)) return true;\n    seen.add(n);\n  }\n  return false;\n}\n",
        },
    },
    {
        "id": "prob-valid-anagram",
        "slug": "valid-anagram",
        "title": "Valid Anagram",
        "description": "Given two strings s and t, return true if t is an anagram of s (same characters with identical frequencies), and false otherwise.",
        "category": "strings",
        "difficulty": "introductory",
        "starter_code": {
            "python": "def is_anagram(s, t):\n    # Build your own logic here\n    pass\n",
            "javascript": "function isAnagram(s, t) {\n  // Build your own logic here\n}\n",
        },
        "public_test_cases": [
            {"input": "s='anagram', t='nagaram'", "expected": "true"},
            {"input": "s='rat', t='car'", "expected": "false"},
        ],
        "hidden_test_cases": [
            {"input": "s='ab', t='a'", "expected": "false"},
            {"input": "s='aacc', t='ccac'", "expected": "false"},
        ],
        "constraints": ["1 <= s.length, t.length <= 5 * 10^4"],
        "approach_checkpoints": [
            {"id": "va_app_1", "weight": 20, "label": "Uses a valid anagram strategy (frequency map/array count or sorting both strings)"},
            {"id": "va_app_2", "weight": 20, "label": "Verifies exact character frequency equality rather than mere set membership"},
        ],
        "logic_checkpoints": [
            {"id": "va_log_1", "weight": 15, "label": "Checks or handles unequal string lengths cleanly"},
            {"id": "va_log_2", "weight": 15, "label": "Handles repeated characters with mismatched counts (e.g. 'aacc' vs 'ccac')"},
        ],
        "reference_solution": {
            "python": "def is_anagram(s, t):\n    if len(s) != len(t):\n        return False\n    counts = {}\n    for ch in s:\n        counts[ch] = counts.get(ch, 0) + 1\n    for ch in t:\n        if ch not in counts or counts[ch] == 0:\n            return False\n        counts[ch] -= 1\n    return True\n",
            "javascript": "function isAnagram(s, t) {\n  if (s.length !== t.length) return false;\n  const counts = {};\n  for (const ch of s) counts[ch] = (counts[ch] || 0) + 1;\n  for (const ch of t) {\n    if (!counts[ch]) return false;\n    counts[ch]--;\n  }\n  return true;\n}\n",
        },
    },
    {
        "id": "prob-maximum-subarray",
        "slug": "maximum-subarray",
        "title": "Maximum Subarray",
        "description": "Given an integer array nums, find the contiguous subarray with the largest sum and return its sum.",
        "category": "arrays",
        "difficulty": "intermediate",
        "starter_code": {
            "python": "def max_subarray(nums):\n    # Build your own logic here\n    pass\n",
            "javascript": "function maxSubarray(nums) {\n  // Build your own logic here\n}\n",
        },
        "public_test_cases": [
            {"input": "nums=[-2, 1, -3, 4, -1, 2, 1, -5, 4]", "expected": "6"},
            {"input": "nums=[1]", "expected": "1"},
        ],
        "hidden_test_cases": [
            {"input": "nums=[-5, -2, -9]", "expected": "-2"},
            {"input": "nums=[5, 4, -1, 7, 8]", "expected": "23"},
        ],
        "constraints": ["1 <= nums.length <= 10^5", "-10^4 <= nums[i] <= 10^4"],
        "approach_checkpoints": [
            {"id": "ms_app_1", "weight": 20, "label": "Uses a valid contiguous subarray strategy (Kadane's algorithm, DP, divide-and-conquer, or prefix sum)"},
            {"id": "ms_app_2", "weight": 20, "label": "Maintains both the current best ending here and global maximum correctly"},
        ],
        "logic_checkpoints": [
            {"id": "ms_log_1", "weight": 15, "label": "Initializes best sum from array elements (not blindly 0) so all-negative inputs work"},
            {"id": "ms_log_2", "weight": 15, "label": "Handles single-element arrays and resets running sum when starting fresh is better"},
        ],
        "reference_solution": {
            "python": "def max_subarray(nums):\n    cur = best = nums[0]\n    for n in nums[1:]:\n        cur = max(n, cur + n)\n        best = max(best, cur)\n    return best\n",
            "javascript": "function maxSubarray(nums) {\n  let cur = nums[0], best = nums[0];\n  for (let i = 1; i < nums.length; i++) {\n    cur = Math.max(nums[i], cur + nums[i]);\n    best = Math.max(best, cur);\n  }\n  return best;\n}\n",
        },
    },
    {
        "id": "prob-move-zeroes",
        "slug": "move-zeroes",
        "title": "Move Zeroes",
        "description": "Given an integer array nums, return an array with all 0s moved to the end while keeping the relative order of the non-zero elements.",
        "category": "two_pointers",
        "difficulty": "introductory",
        "starter_code": {
            "python": "def move_zeroes(nums):\n    # Build your own logic here\n    pass\n",
            "javascript": "function moveZeroes(nums) {\n  // Build your own logic here\n}\n",
        },
        "public_test_cases": [
            {"input": "nums=[0, 1, 0, 3, 12]", "expected": "[1, 3, 12, 0, 0]"},
            {"input": "nums=[0]", "expected": "[0]"},
        ],
        "hidden_test_cases": [
            {"input": "nums=[1, 2, 3]", "expected": "[1, 2, 3]"},
            {"input": "nums=[0, 0, 1, 0, 2]", "expected": "[1, 2, 0, 0, 0]"},
        ],
        "constraints": ["1 <= nums.length <= 10^4"],
        "approach_checkpoints": [
            {"id": "mz_app_1", "weight": 20, "label": "Uses a valid order-preserving partition strategy (write pointer, swap two pointers, or filtered rebuild)"},
            {"id": "mz_app_2", "weight": 20, "label": "Preserves the exact relative order of all non-zero elements"},
        ],
        "logic_checkpoints": [
            {"id": "mz_log_1", "weight": 15, "label": "Places the exact count of zeroes at the tail without losing elements"},
            {"id": "mz_log_2", "weight": 15, "label": "Handles arrays with all zeroes, no zeroes, and consecutive zeroes"},
        ],
        "reference_solution": {
            "python": "def move_zeroes(nums):\n    insert_pos = 0\n    for i in range(len(nums)):\n        if nums[i] != 0:\n            nums[insert_pos], nums[i] = nums[i], nums[insert_pos]\n            insert_pos += 1\n    return nums\n",
            "javascript": "function moveZeroes(nums) {\n  let pos = 0;\n  for (let i = 0; i < nums.length; i++) {\n    if (nums[i] !== 0) {\n      [nums[pos], nums[i]] = [nums[i], nums[pos]];\n      pos++;\n    }\n  }\n  return nums;\n}\n",
        },
    },
    {
        "id": "prob-valid-parentheses",
        "slug": "valid-parentheses",
        "title": "Valid Parentheses",
        "description": "Given a string s containing only '(', ')', '{', '}', '[' and ']', return true if the brackets are validly matched and nested in the correct order.",
        "category": "stacks",
        "difficulty": "foundational",
        "starter_code": {
            "python": "def is_valid_parentheses(s):\n    # Build your own logic here\n    pass\n",
            "javascript": "function isValidParentheses(s) {\n  // Build your own logic here\n}\n",
        },
        "public_test_cases": [
            {"input": "s='()[]{}'", "expected": "true"},
            {"input": "s='(]'", "expected": "false"},
        ],
        "hidden_test_cases": [
            {"input": "s='([)]'", "expected": "false"},
            {"input": "s='{[]}'", "expected": "true"},
        ],
        "constraints": ["1 <= s.length <= 10^4"],
        "approach_checkpoints": [
            {"id": "pa_app_1", "weight": 20, "label": "Uses a valid LIFO bracket-matching strategy (stack or iterative pair reduction)"},
            {"id": "pa_app_2", "weight": 20, "label": "Maps each closing bracket strictly to its matching opening bracket"},
        ],
        "logic_checkpoints": [
            {"id": "pa_log_1", "weight": 15, "label": "Rejects mismatched nesting order (e.g. '([)]') and closing bracket on empty stack"},
            {"id": "pa_log_2", "weight": 15, "label": "Verifies no unclosed opening brackets remain at the end"},
        ],
        "reference_solution": {
            "python": "def is_valid_parentheses(s):\n    pairs = {')': '(', ']': '[', '}': '{'}\n    stack = []\n    for ch in s:\n        if ch in pairs:\n            if not stack or stack.pop() != pairs[ch]:\n                return False\n        else:\n            stack.append(ch)\n    return len(stack) == 0\n",
            "javascript": "function isValidParentheses(s) {\n  const pairs = { ')': '(', ']': '[', '}': '{' };\n  const stack = [];\n  for (const ch of s) {\n    if (pairs[ch]) {\n      if (!stack.length || stack.pop() !== pairs[ch]) return false;\n    } else {\n      stack.push(ch);\n    }\n  }\n  return stack.length === 0;\n}\n",
        },
    },
    {
        "id": "prob-binary-search",
        "slug": "binary-search",
        "title": "Binary Search",
        "description": "Given a sorted integer array nums and a target integer, return the index of target if found, otherwise return -1.",
        "category": "binary_search",
        "difficulty": "foundational",
        "starter_code": {
            "python": "def binary_search(nums, target):\n    # Build your own logic here\n    pass\n",
            "javascript": "function binarySearch(nums, target) {\n  // Build your own logic here\n}\n",
        },
        "public_test_cases": [
            {"input": "nums=[-1, 0, 3, 5, 9, 12], target=9", "expected": "4"},
            {"input": "nums=[-1, 0, 3, 5, 9, 12], target=2", "expected": "-1"},
        ],
        "hidden_test_cases": [
            {"input": "nums=[5], target=5", "expected": "0"},
            {"input": "nums=[], target=1", "expected": "-1"},
        ],
        "constraints": ["0 <= nums.length <= 10^4", "nums is sorted in ascending order"],
        "approach_checkpoints": [
            {"id": "bi_app_1", "weight": 20, "label": "Uses a valid sorted-search strategy (binary search halving or equivalent accurate index search)"},
            {"id": "bi_app_2", "weight": 20, "label": "Maintains search boundaries properly without infinite loops"},
        ],
        "logic_checkpoints": [
            {"id": "bi_log_1", "weight": 15, "label": "Updates left/right bounds safely (mid + 1 / mid - 1) and uses inclusive loop condition"},
            {"id": "bi_log_2", "weight": 15, "label": "Handles empty arrays, single-element arrays, and missing targets returning -1"},
        ],
        "reference_solution": {
            "python": "def binary_search(nums, target):\n    lo, hi = 0, len(nums) - 1\n    while lo <= hi:\n        mid = lo + (hi - lo) // 2\n        if nums[mid] == target:\n            return mid\n        if nums[mid] < target:\n            lo = mid + 1\n        else:\n            hi = mid - 1\n    return -1\n",
            "javascript": "function binarySearch(nums, target) {\n  let lo = 0, hi = nums.length - 1;\n  while (lo <= hi) {\n    const mid = lo + Math.floor((hi - lo) / 2);\n    if (nums[mid] === target) return mid;\n    if (nums[mid] < target) lo = mid + 1;\n    else hi = mid - 1;\n  }\n  return -1;\n}\n",
        },
    },
    {
        "id": "prob-longest-common-prefix",
        "slug": "longest-common-prefix",
        "title": "Longest Common Prefix",
        "description": "Given an array of strings strs, return the longest common prefix string shared by all strings, or an empty string '' if none exists.",
        "category": "strings",
        "difficulty": "introductory",
        "starter_code": {
            "python": "def longest_common_prefix(strs):\n    # Build your own logic here\n    pass\n",
            "javascript": "function longestCommonPrefix(strs) {\n  // Build your own logic here\n}\n",
        },
        "public_test_cases": [
            {"input": "strs=['flower', 'flow', 'flight']", "expected": "fl"},
            {"input": "strs=['dog', 'racecar', 'car']", "expected": ""},
        ],
        "hidden_test_cases": [
            {"input": "strs=['alone']", "expected": "alone"},
            {"input": "strs=['inter', 'internal', '']", "expected": ""},
        ],
        "constraints": ["1 <= strs.length <= 200"],
        "approach_checkpoints": [
            {"id": "lc_app_1", "weight": 20, "label": "Uses a valid prefix-matching strategy (vertical scan, horizontal shrink, sort + compare ends, or trie)"},
            {"id": "lc_app_2", "weight": 20, "label": "Stops prefix growth at the first mismatch or end of the shortest string"},
        ],
        "logic_checkpoints": [
            {"id": "lc_log_1", "weight": 15, "label": "Handles empty array or empty string inside the list cleanly"},
            {"id": "lc_log_2", "weight": 15, "label": "Returns the full string when only one string is present"},
        ],
        "reference_solution": {
            "python": "def longest_common_prefix(strs):\n    if not strs:\n        return ''\n    prefix = strs[0]\n    for s in strs[1:]:\n        while not s.startswith(prefix):\n            prefix = prefix[:-1]\n            if not prefix:\n                return ''\n    return prefix\n",
            "javascript": "function longestCommonPrefix(strs) {\n  if (!strs.length) return '';\n  let prefix = strs[0];\n  for (let i = 1; i < strs.length; i++) {\n    while (!strs[i].startsWith(prefix)) {\n      prefix = prefix.slice(0, -1);\n      if (!prefix) return '';\n    }\n  }\n  return prefix;\n}\n",
        },
    },
    {
        "id": "prob-missing-number",
        "slug": "missing-number",
        "title": "Missing Number",
        "description": "Given an array nums containing n distinct numbers in the range [0, n], return the single number in that range missing from the array.",
        "category": "arrays",
        "difficulty": "introductory",
        "starter_code": {
            "python": "def missing_number(nums):\n    # Build your own logic here\n    pass\n",
            "javascript": "function missingNumber(nums) {\n  // Build your own logic here\n}\n",
        },
        "public_test_cases": [
            {"input": "nums=[3, 0, 1]", "expected": "2"},
            {"input": "nums=[0, 1]", "expected": "2"},
        ],
        "hidden_test_cases": [
            {"input": "nums=[9, 6, 4, 2, 3, 5, 7, 0, 1]", "expected": "8"},
            {"input": "nums=[1]", "expected": "0"},
        ],
        "constraints": ["n == nums.length", "0 <= nums[i] <= n"],
        "approach_checkpoints": [
            {"id": "mn_app_1", "weight": 20, "label": "Uses a valid missing-element strategy (Gauss sum formula, XOR, hash set, or sorting)"},
            {"id": "mn_app_2", "weight": 20, "label": "Compares the full expected range [0..n] against the actual elements present"},
        ],
        "logic_checkpoints": [
            {"id": "mn_log_1", "weight": 15, "label": "Handles boundary values where 0 or n itself is missing"},
            {"id": "mn_log_2", "weight": 15, "label": "Avoids off-by-one errors in n vs len(nums)"},
        ],
        "reference_solution": {
            "python": "def missing_number(nums):\n    n = len(nums)\n    return n * (n + 1) // 2 - sum(nums)\n",
            "javascript": "function missingNumber(nums) {\n  const n = nums.length;\n  const expected = (n * (n + 1)) / 2;\n  const actual = nums.reduce((a, b) => a + b, 0);\n  return expected - actual;\n}\n",
        },
    },
    {
        "id": "prob-single-number",
        "slug": "single-number",
        "title": "Single Number",
        "description": "Given a non-empty array of integers nums where every element appears twice except for one, find and return that single unique element.",
        "category": "hash_maps",
        "difficulty": "introductory",
        "starter_code": {
            "python": "def single_number(nums):\n    # Build your own logic here\n    pass\n",
            "javascript": "function singleNumber(nums) {\n  // Build your own logic here\n}\n",
        },
        "public_test_cases": [
            {"input": "nums=[2, 2, 1]", "expected": "1"},
            {"input": "nums=[4, 1, 2, 1, 2]", "expected": "4"},
        ],
        "hidden_test_cases": [
            {"input": "nums=[1]", "expected": "1"},
            {"input": "nums=[-3, 7, -3]", "expected": "7"},
        ],
        "constraints": ["1 <= nums.length <= 3 * 10^4"],
        "approach_checkpoints": [
            {"id": "sn_app_1", "weight": 20, "label": "Uses a valid unique-element strategy (XOR cancellation, hash map frequency count, or set/sort)"},
            {"id": "sn_app_2", "weight": 20, "label": "Accurately cancels out or ignores elements that appear twice"},
        ],
        "logic_checkpoints": [
            {"id": "sn_log_1", "weight": 15, "label": "Handles single-element arrays cleanly"},
            {"id": "sn_log_2", "weight": 15, "label": "Works correctly with negative integers and zeroes"},
        ],
        "reference_solution": {
            "python": "def single_number(nums):\n    res = 0\n    for n in nums:\n        res ^= n\n    return res\n",
            "javascript": "function singleNumber(nums) {\n  let res = 0;\n  for (const n of nums) res ^= n;\n  return res;\n}\n",
        },
    },
]
