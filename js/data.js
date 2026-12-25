/**
 * ALTA - Data Store (Clean Onboarding & Real Initial States)
 * Zero invented progress: New users start with honest Level 1, 0 streak, 0 tokens, and Day 1 of the 90-Day Challenge.
 */

const ALTA_DATA = {
  user: {
    name: "Alex Johnson",
    username: "@alexj_dev",
    email: "alex.johnson@example.com",
    avatar: "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150&auto=format&fit=crop&q=80",
    level: 1,
    levelTitle: "Logic Novice",
    xp: 0,
    xpToNext: 250,
    tokens: 0,
    streak: 0,
    preferredLanguage: "Python",
    joinedDate: "Today",
    role: "Apprentice Learner",
    bio: "Starting the ALTA 90-Day Challenge to build permanent algorithmic reasoning."
  },

  quotes: [
    {
      quote: "First, solve the problem. Then, write the code.",
      author: "John Johnson",
      tip: "Before typing a single line, explain your logic in plain English to your rubber duck or AI mentor."
    },
    {
      quote: "The secret to building complex logic is decomposing it into atomic truths.",
      author: "Edsger W. Dijkstra",
      tip: "Notice patterns: if you are comparing pairs, ask whether sorting or hashing reduces quadratic time."
    },
    {
      quote: "Experience is the name everyone gives to their mistakes.",
      author: "Oscar Wilde",
      tip: "Embrace edge cases like empty arrays, zero targets, and duplicates early in your mental dry-run."
    }
  ],

  weeklyActivity: {
    days: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    minutes: [0, 0, 0, 0, 0, 0, 0],
    problemsSolved: [0, 0, 0, 0, 0, 0, 0]
  },

  skills: [
    { name: "Logic & Conditionals", mastery: 0, status: "Not Started", color: "#10B981" },
    { name: "Array Manipulation", mastery: 0, status: "Not Started", color: "#00F2FE" },
    { name: "Hash Maps & Sets", mastery: 0, status: "Not Started", color: "#A855F7" },
    { name: "Time & Space Complexity", mastery: 0, status: "Not Started", color: "#3B82F6" },
    { name: "Recursion & Trees", mastery: 0, status: "Not Started", color: "#F59E0B" }
  ],

  // Honest empty state for new user
  recentActivities: [],

  // All 8 badges start locked with transparent progression targets
  badges: [
    {
      id: "b1",
      title: "First Problem Solved",
      tier: "Common",
      icon: "🎯",
      description: "Successfully solve your first logic challenge independently.",
      earnedDate: null,
      unlocked: false,
      progress: 0,
      progressLabel: "0 / 1 solved"
    },
    {
      id: "b2",
      title: "7-Day Streak",
      tier: "Common",
      icon: "🔥",
      description: "Maintain a continuous daily coding streak for 7 consecutive days.",
      earnedDate: null,
      unlocked: false,
      progress: 0,
      progressLabel: "0 / 7 streak days"
    },
    {
      id: "b3",
      title: "Logic Builder",
      tier: "Rare",
      icon: "🧩",
      description: "Complete 15 foundational logic and conditional reasoning exercises.",
      earnedDate: null,
      unlocked: false,
      progress: 0,
      progressLabel: "0 / 15 tasks"
    },
    {
      id: "b4",
      title: "Hint-Free Hero",
      tier: "Epic",
      icon: "⚡",
      description: "Solve 10 original problems without unlocking any hints.",
      earnedDate: null,
      unlocked: false,
      progress: 0,
      progressLabel: "0 / 10 hint-free"
    },
    {
      id: "b5",
      title: "Array Explorer",
      tier: "Rare",
      icon: "📊",
      description: "Master pointer arithmetic, in-place swaps, and sliding windows.",
      earnedDate: null,
      unlocked: false,
      progress: 0,
      progressLabel: "0 / 5 array drills"
    },
    {
      id: "b6",
      title: "Debugging Expert",
      tier: "Rare",
      icon: "🐞",
      description: "Diagnose and resolve 20 intentional edge-case bugs.",
      earnedDate: null,
      unlocked: false,
      progress: 0,
      progressLabel: "0 / 20 bugs resolved"
    },
    {
      id: "b7",
      title: "30-Day Consistency",
      tier: "Epic",
      icon: "🛡️",
      description: "Demonstrate 30 days of genuine active logic practice.",
      earnedDate: null,
      unlocked: false,
      progress: 0,
      progressLabel: "0 / 30 active days"
    },
    {
      id: "b8",
      title: "90-Day Achiever",
      tier: "Legendary",
      icon: "👑",
      description: "Complete all 90-Day Challenge milestones and capstone assessment.",
      earnedDate: null,
      unlocked: false,
      progress: 0,
      progressLabel: "Day 1 / 90 days"
    }
  ],

  leaderboard: {
    podium: [
      {
        rank: 1,
        name: "Sofia Vance",
        avatar: "https://images.unsplash.com/photo-1494790108377-be9c29b29330?w=150&auto=format&fit=crop&q=80",
        level: 19,
        tokens: 3840,
        independentRate: "94.8%",
        streak: 42,
        badge: "Grandmaster"
      },
      {
        rank: 2,
        name: "Chen Wei",
        avatar: "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=150&auto=format&fit=crop&q=80",
        level: 17,
        tokens: 3410,
        independentRate: "91.2%",
        streak: 35,
        badge: "Algorithmic Master"
      },
      {
        rank: 3,
        name: "Marcus Brody",
        avatar: "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?w=150&auto=format&fit=crop&q=80",
        level: 16,
        tokens: 3120,
        independentRate: "89.5%",
        streak: 28,
        badge: "Code Virtuoso"
      }
    ],
    rankings: [
      { rank: 4, name: "Elena Rostova", level: 15, tokens: 2890, independentRate: "88.0%", streak: 21 },
      { rank: 5, name: "Devon Clark", level: 14, tokens: 2650, independentRate: "86.5%", streak: 19 },
      { rank: 6, name: "Aisha Patel", level: 13, tokens: 2100, independentRate: "85.0%", streak: 17 },
      { rank: 7, name: "Liam O'Connor", level: 11, tokens: 1320, independentRate: "81.0%", streak: 12 },
      { rank: 8, name: "Zara Kim", level: 10, tokens: 1180, independentRate: "79.5%", streak: 9 },
      { rank: 9, name: "Tariq Mansoor", level: 9, tokens: 980, independentRate: "78.0%", streak: 8 },
      { rank: 10, name: "Alex Johnson (You)", level: 1, tokens: 0, independentRate: "--%", streak: 0, isUser: true }
    ]
  },

  // 90-Day Challenge: Day 1 honest start
  challenge90Days: {
    startDate: "Today",
    currentDay: 1,
    activeDays: 0,
    streak: 0,
    totalCodingTasksCompleted: 0,
    originalProblemsSolved: 0,
    independentSolvingPerformance: 0.0,
    skillImprovementPercent: "0%",
    finalAssessmentStatus: "Locked until Day 80 & 60 Tasks Completed",
    eligibilityStatus: "Not Eligible", // Starts as Not Eligible
    milestones: [
      { week: 1, title: "Algorithmic Intuition & Logic Foundations", status: "in-progress", tasks: 6, completedTasks: 0 },
      { week: 2, title: "Array Traversal & In-Place Pointer Manipulation", status: "locked", tasks: 7, completedTasks: 0 },
      { week: 3, title: "Hash Tables, Space-Time Tradeoffs & Lookup Sets", status: "locked", tasks: 8, completedTasks: 0 },
      { week: 4, title: "Two-Pointer Strategy & Sliding Windows", status: "locked", tasks: 8, completedTasks: 0 },
      { week: 5, title: "Stack & Queue Mechanics in Logic Framing", status: "locked", tasks: 7, completedTasks: 0 },
      { week: 6, title: "Binary Search & Divide-and-Conquer Mental Models", status: "locked", tasks: 5, completedTasks: 0 },
      { week: 7, title: "Recursion Trees & Backtracking Deconstruction", status: "locked", tasks: 6, completedTasks: 0 },
      { week: 8, title: "Dynamic Programming Memoization vs Tabulation", status: "locked", tasks: 7, completedTasks: 0 },
      { week: 9, title: "Graph Traversal BFS & DFS Decomposition", status: "locked", tasks: 6, completedTasks: 0 },
      { week: 10, title: "Advanced Data Structures & Heap Priority", status: "locked", tasks: 6, completedTasks: 0 },
      { week: 11, title: "Complex Transfer Problems & Stress Testing", status: "locked", tasks: 8, completedTasks: 0 },
      { week: 12, title: "Capstone Blind Assessment & Certification Defense", status: "locked", tasks: 4, completedTasks: 0 }
    ]
  },

  // Honest empty wallet for new user
  tokenTransactions: [],

  // Public catalog metadata ONLY (zero reference solutions, checkpoints, or hidden tests)
  problemsCatalog: [
    { id: "two-sum", title: "Two Sum", difficulty: "Foundational", description: "Given an array of integers nums and an integer target, return indices of the two numbers such that they add up to target. You may not use the same element twice." },
    { id: "valid-palindrome", title: "Valid Palindrome", difficulty: "Introductory", description: "Given a string s, return true if it is a palindrome after converting all uppercase letters into lowercase and removing non-alphanumeric characters." },
    { id: "best-time-to-buy-sell-stock", title: "Best Time to Buy and Sell Stock", difficulty: "Foundational", description: "Given an array prices where prices[i] is the stock price on day i, maximize profit by choosing one day to buy and a future day to sell." },
    { id: "contains-duplicate", title: "Contains Duplicate", difficulty: "Introductory", description: "Given an integer array nums, return true if any value appears at least twice in the array." },
    { id: "valid-anagram", title: "Valid Anagram", difficulty: "Introductory", description: "Given two strings s and t, return true if t is an anagram of s." },
    { id: "maximum-subarray", title: "Maximum Subarray", difficulty: "Intermediate", description: "Given an integer array nums, find the contiguous subarray with the largest sum and return its sum." },
    { id: "move-zeroes", title: "Move Zeroes", difficulty: "Introductory", description: "Move all zeroes to the end while keeping the relative order of non-zero elements." },
    { id: "valid-parentheses", title: "Valid Parentheses", difficulty: "Foundational", description: "Given a string containing '()', '{}', '[]', return true if brackets are validly matched and nested." },
    { id: "binary-search", title: "Binary Search", difficulty: "Foundational", description: "Given a sorted array nums and a target, return its index or -1 if missing." },
    { id: "longest-common-prefix", title: "Longest Common Prefix", difficulty: "Introductory", description: "Return the longest common prefix string shared by all strings in the array." },
    { id: "missing-number", title: "Missing Number", difficulty: "Introductory", description: "Given n distinct numbers in [0, n], return the single missing number." },
    { id: "single-number", title: "Single Number", difficulty: "Introductory", description: "Every element appears twice except one — return the unique element." }
  ]
};

if (typeof window !== "undefined") {
  window.ALTA_DATA = ALTA_DATA;
}
