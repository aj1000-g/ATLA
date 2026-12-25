/**
 * ALTA - Unified Frontend API Client
 * Connects the UI to the FastAPI backend.
 * SECURITY: Offline mode NEVER contains or returns reference solutions,
 * scoring checkpoints, hidden tests, or fake unlock statuses.
 */

const ALTA_API_CLIENT = {
  config: {
    supabaseUrl: window.ENV?.VITE_SUPABASE_URL || "",
    supabaseAnonKey: window.ENV?.VITE_SUPABASE_ANON_KEY || "",
    serverApiUrl: window.ENV?.VITE_SERVER_API_URL || "http://127.0.0.1:8000/api",
    useLiveBackend: false,
    authToken: localStorage.getItem("alta_auth_token") || ""
  },

  _headers: function() {
    const headers = { "Content-Type": "application/json" };
    if (this.config.authToken) {
      headers["Authorization"] = `Bearer ${this.config.authToken}`;
    }
    return headers;
  },

  _offlineError: function(feature = "This feature") {
    return {
      ok: false,
      offline: true,
      status: 0,
      error: `${feature} requires the live ALTA backend server (http://127.0.0.1:8000). Start the server and log in to continue.`
    };
  },

  _request: async function(path, options = {}, feature = "Request") {
    if (!this.config.useLiveBackend) {
      return this._offlineError(feature);
    }
    try {
      const res = await fetch(`${this.config.serverApiUrl}${path}`, {
        ...options,
        headers: { ...this._headers(), ...(options.headers || {}) }
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        return {
          ok: false,
          status: res.status,
          error: data.detail || data.error || `HTTP ${res.status}`,
          data
        };
      }
      return { ok: true, status: res.status, data };
    } catch (err) {
      return { ok: false, offline: true, status: 0, error: err.message };
    }
  },

  setToken: function(token) {
    this.config.authToken = token || "";
    if (token) {
      localStorage.setItem("alta_auth_token", token);
    } else {
      localStorage.removeItem("alta_auth_token");
    }
  },

  init: async function() {
    try {
      const res = await fetch(`${this.config.serverApiUrl}/health`, { method: "GET" });
      if (res.ok) {
        const health = await res.json();
        this.config.useLiveBackend = true;
        console.log("[ALTA API Client] Live FastAPI backend connected:", health.services);
        return true;
      }
    } catch (_) {
      // Backend offline
    }
    this.config.useLiveBackend = false;
    console.log("[ALTA API Client] Backend offline. AI discussion, scoring, and unlocks remain strictly locked.");
    return false;
  },

  // 1. AUTHENTICATION
  auth: {
    async login(email, password) {
      const r = await ALTA_API_CLIENT._request("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password })
      }, "Login");
      if (!r.ok) return { user: null, error: r.error };
      if (r.data.token) ALTA_API_CLIENT.setToken(r.data.token);
      return { user: r.data.user, token: r.data.token, error: null };
    },

    async signup(email, password, fullName) {
      const r = await ALTA_API_CLIENT._request("/auth/signup", {
        method: "POST",
        body: JSON.stringify({ email, password, full_name: fullName })
      }, "Signup");
      if (!r.ok) return { user: null, error: r.error };
      if (r.data.token) ALTA_API_CLIENT.setToken(r.data.token);
      return { user: r.data.user, token: r.data.token, error: null };
    },

    async me() {
      if (!ALTA_API_CLIENT.config.authToken) return null;
      const r = await ALTA_API_CLIENT._request("/auth/me", { method: "GET" }, "Profile");
      return r.ok ? r.data : null;
    }
  },

  // 2. PROBLEMS, STATE, SOLUTION & WALKTHROUGH
  problems: {
    async search(query = "") {
      const q = encodeURIComponent(query || "");
      return ALTA_API_CLIENT._request(`/problems${q ? `?q=${q}` : ""}`, { method: "GET" }, "Problem search");
    },

    async get(problemId) {
      return ALTA_API_CLIENT._request(`/problems/${encodeURIComponent(problemId)}`, { method: "GET" }, "Problem details");
    },

    async getState(problemId) {
      return ALTA_API_CLIENT._request(`/problems/${encodeURIComponent(problemId)}/state`, { method: "GET" }, "Problem state");
    },

    async getSolution(problemId, language = "python") {
      return ALTA_API_CLIENT._request(
        `/problems/${encodeURIComponent(problemId)}/solution?language=${encodeURIComponent(language)}`,
        { method: "GET" },
        "Reference solution"
      );
    },

    async getWalkthrough(problemId) {
      return ALTA_API_CLIENT._request(
        `/problems/${encodeURIComponent(problemId)}/walkthrough`,
        { method: "GET" },
        "Guided walkthrough"
      );
    }
  },

  sessions: {
    async create(problemId, initialLevel = "beginner") {
      return ALTA_API_CLIENT._request("/sessions", {
        method: "POST",
        body: JSON.stringify({ problem_id: problemId, initial_level: initialLevel.toLowerCase() })
      }, "Learning session");
    }
  },

  // 3. AI DIAGNOSTIC, PRACTICE ROUNDS & HINTS
  ai: {
    async requestDiagnosticQuestion(problemId, userHistory = [], sessionId = null, step = 1, finalize = false) {
      return ALTA_API_CLIENT._request("/ai/diagnostic", {
        method: "POST",
        body: JSON.stringify({ problemId, userHistory, sessionId, step, finalize })
      }, "Logic discussion");
    },

    async generatePracticeRound(problemId, sessionId = null, language = "python", weakPoints = []) {
      return ALTA_API_CLIENT._request("/ai/practice-round", {
        method: "POST",
        body: JSON.stringify({ problemId, sessionId, language: language.toLowerCase(), weakPoints })
      }, "Practice Round generation");
    },

    async requestProgressiveHint(problemId, stage, codeAttempt = "", sessionId = null) {
      return ALTA_API_CLIENT._request("/ai/hint", {
        method: "POST",
        body: JSON.stringify({ problemId, stage, codeAttempt, sessionId })
      }, "Hints");
    }
  },

  // 4. CODE EXECUTION & SCORING
  runner: {
    async executePracticeTask(code, language, taskId, sessionId = null) {
      return ALTA_API_CLIENT._request("/code/execute", {
        method: "POST",
        body: JSON.stringify({
          code,
          language: language.toLowerCase(),
          taskId,
          sessionId,
          isOriginalProblem: false
        })
      }, "Practice task verification");
    },

    async submitOriginalProblem(code, language, problemId, sessionId = null, hintsUsedCount = 0) {
      return ALTA_API_CLIENT._request("/code/execute", {
        method: "POST",
        body: JSON.stringify({
          code,
          language: language.toLowerCase(),
          problemId,
          sessionId,
          isOriginalProblem: true,
          hintsUsedCount
        })
      }, "Original problem scoring");
    }
  },

  // 5. UNLOCK & GAMIFICATION
  security: {
    async verifyOriginalUnlock(sessionId, problemId) {
      return ALTA_API_CLIENT._request("/unlock/verify", {
        method: "POST",
        body: JSON.stringify({ sessionId, problemId })
      }, "Unlock check");
    }
  },

  // 6. CERTIFICATES
  certificates: {
    async checkEligibility() {
      return ALTA_API_CLIENT._request("/certificates/check", { method: "GET" }, "Certificate check");
    },

    async verifyCertificateByNumber(certificateNumber) {
      return ALTA_API_CLIENT._request(
        `/certificates/verify/${encodeURIComponent(certificateNumber)}`,
        { method: "GET" },
        "Certificate verification"
      );
    }
  }
};

if (typeof window !== "undefined") {
  window.ALTA_API_CLIENT = ALTA_API_CLIENT;
  ALTA_API_CLIENT.init();
}
