/**
 * ALTA - AI Engine & Server-Verified Learning Flow
 * Flow:
 * 1. Search & select a problem
 * 2. ~5-minute soft-guided Logic Discussion (no forced timer; never reveals solution)
 * 3. Practice Round: 4 related unique questions (public + hidden tests)
 * 4. Original problem unlocks strictly after all 4 pass
 * 5. Server scores attempt: 40 (Approach) + 30 (Logic/Edge Cases) + 30 (Tests) = 100
 * 6. < 60%: new round of 4 non-repeated questions; walkthrough unlocks after 3 failed rounds
 * 7. >= 60%: reference solution & Hint Stage 5 unlock server-side
 */

const ALTA_AI = {
  currentProblem: null,
  sessionId: null,
  language: "python",
  diagnosticStep: 1,
  chatHistory: [],
  weakPoints: [],
  currentRound: null,
  currentTaskIndex: 0,
  hintsUnlocked: 0,
  isOriginalUnlocked: false,
  isSolutionUnlocked: false,
  failedRoundsCount: 0,
  walkthroughAvailable: false,
  lastScore: null,

  init: function() {
    this.currentProblem = ALTA_DATA.problemsCatalog[0];
    this.setupGlobalAssistant();
    this.renderSearchResults(ALTA_DATA.problemsCatalog);
  },

  // STEP 1: Search & pick a problem
  searchProblems: async function(query) {
    const res = await ALTA_API_CLIENT.problems.search(query || "");
    if (res.ok && res.data && Array.isArray(res.data.problems)) {
      this.renderSearchResults(res.data.problems);
      return;
    }
    const q = (query || "").toLowerCase().trim();
    const local = ALTA_DATA.problemsCatalog.filter(p =>
      !q || p.title.toLowerCase().includes(q) || p.description.toLowerCase().includes(q)
    );
    this.renderSearchResults(local);
  },

  renderSearchResults: function(list) {
    const box = document.getElementById("problemSearchResults");
    if (!box) return;
    if (!list.length) {
      box.innerHTML = '<div class="text-xs text-slate-400 p-3">No matching problems found.</div>';
      return;
    }
    box.innerHTML = list.map(p => `
      <button type="button" onclick="ALTA_AI.selectProblem('${p.id}')"
        class="text-left px-3 py-2 rounded-lg bg-slate-900/70 hover:bg-cyan-950/50 border border-white/10 hover:border-cyan-500/40 transition-all text-xs">
        <div class="font-bold text-white">${p.title}</div>
        <div class="text-[11px] text-slate-400 truncate">${p.difficulty || "Foundational"}</div>
      </button>
    `).join("");
  },

  selectProblem: async function(problemId) {
    const found = ALTA_DATA.problemsCatalog.find(p => p.id === problemId || p.slug === problemId);
    if (found) {
      this.currentProblem = found;
      const t = document.getElementById("problemTitleInput");
      const d = document.getElementById("problemDescInput");
      if (t) t.value = found.title;
      if (d) d.value = found.description;
    }
    const res = await ALTA_API_CLIENT.problems.get(problemId);
    if (res.ok) {
      this.currentProblem = res.data;
      const t = document.getElementById("problemTitleInput");
      const d = document.getElementById("problemDescInput");
      if (t) t.value = res.data.title;
      if (d) d.value = res.data.description;
      if (res.data.state) this.syncStateFromServer(res.data.state);
    }
  },

  loadPresetProblem: function(problemId) {
    this.selectProblem(problemId);
  },

  syncStateFromServer: function(state) {
    if (!state) return;
    this.sessionId = state.sessionId || this.sessionId;
    this.weakPoints = state.weakPoints || [];
    this.isOriginalUnlocked = Boolean(state.isProblemUnlocked);
    this.isSolutionUnlocked = Boolean(state.isSolutionUnlocked);
    this.failedRoundsCount = Number(state.failedRoundsCount || 0);
    this.walkthroughAvailable = Boolean(state.walkthroughAvailable);
    if (state.rounds && state.rounds.length) {
      this.currentRound = state.rounds[state.rounds.length - 1];
    }
    if (state.attempts && state.attempts.length) {
      this.lastScore = state.attempts[0];
    }
  },

  // Start Step 2: Logic Discussion (~5 min soft guide, no forced timer)
  submitProblem: async function(title, description, language, level) {
    this.language = (language || "python").toLowerCase();
    const matched = ALTA_DATA.problemsCatalog.find(
      p => p.title.toLowerCase() === (title || "").trim().toLowerCase()
    );
    const problemId = this.currentProblem?.slug || this.currentProblem?.id || (matched ? matched.id : "two-sum");

    this.diagnosticStep = 1;
    this.chatHistory = [];
    this.hintsUnlocked = 0;

    const chatContainer = document.getElementById("diagnosticChatContainer");
    if (chatContainer) chatContainer.innerHTML = "";

    const sessRes = await ALTA_API_CLIENT.sessions.create(problemId, level || "beginner");
    if (!sessRes.ok) {
      if (sessRes.status === 401 && typeof openAuthModal === "function") {
        openAuthModal("login");
      }
      this._showStatusNotice("diagnosticLiveFeedback", sessRes.error, "error");
      ALTA_APP.goToLearnStep(2);
      return;
    }

    this.currentProblem = {
      ...(this.currentProblem || {}),
      id: sessRes.data.problemId,
      title: sessRes.data.problemTitle,
      description
    };
    this.sessionId = sessRes.data.sessionId;
    this.syncStateFromServer(sessRes.data.state);

    ALTA_APP.goToLearnStep(2);
    await this.renderDiagnosticStep(false);
  },

  // STEP 2: Soft-guided Socratic discussion via live server Gemini
  renderDiagnosticStep: async function(finalize = false) {
    const progressLabel = document.getElementById("diagnosticProgressLabel");
    const chipsContainer = document.getElementById("diagnosticChipsContainer");
    if (progressLabel) {
      progressLabel.textContent = `Logic Discussion (Turn ${this.diagnosticStep} · ~5 min soft guide, no timer)`;
    }
    if (chipsContainer) chipsContainer.innerHTML = '<span class="text-xs text-slate-400">Thinking...</span>';

    const res = await ALTA_API_CLIENT.ai.requestDiagnosticQuestion(
      this.currentProblem.id,
      this.chatHistory,
      this.sessionId,
      this.diagnosticStep,
      finalize
    );

    if (!res.ok) {
      if (chipsContainer) {
        chipsContainer.innerHTML = `
          <button type="button" onclick="ALTA_AI.renderDiagnosticStep(${finalize})"
            class="px-3 py-2 rounded-lg text-xs font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40">
            Retry Discussion
          </button>`;
      }
      this._showStatusNotice("diagnosticLiveFeedback", res.error, "error");
      return;
    }

    const data = res.data;
    this.weakPoints = data.weakPoints || this.weakPoints;
    this.chatHistory.push({ sender: "ai", message: data.aiPrompt });
    this.appendAIMessage(data.aiPrompt);
    this._renderWeakPoints();

    if (chipsContainer) {
      chipsContainer.innerHTML = "";
      (data.suggestedAnswers || []).forEach(ans => {
        const btn = document.createElement("button");
        btn.className = "text-left text-xs bg-slate-800/80 hover:bg-cyan-950/60 border border-white/10 rounded-xl p-3 text-slate-200 transition-all";
        btn.textContent = ans;
        btn.onclick = () => this.handleUserResponse(ans);
        chipsContainer.appendChild(btn);
      });
    }

    const completeBtn = document.getElementById("diagnosticCompleteAction");
    if (completeBtn && this.diagnosticStep >= 2) {
      completeBtn.classList.remove("hidden");
    }
  },

  handleUserResponse: async function(answer) {
    this.appendUserMessage(answer);
    this.chatHistory.push({ sender: "user", message: answer });
    this.diagnosticStep++;
    await this.renderDiagnosticStep(false);
  },

  _renderWeakPoints: function() {
    const box = document.getElementById("diagnosticLiveFeedback");
    if (!box) return;
    if (!this.weakPoints.length) {
      box.innerHTML = '<div class="p-3 bg-slate-900/60 rounded-xl text-slate-400">Share what you tried, why, and where you got stuck.</div>';
      return;
    }
    box.innerHTML = `
      <div class="p-3 bg-cyan-950/30 border border-cyan-500/30 rounded-xl space-y-1.5">
        <p class="text-xs font-bold text-cyan-400">Identified Weak Points</p>
        ${this.weakPoints.map(w => `<div class="text-xs text-slate-200">• ${w}</div>`).join("")}
      </div>`;
  },

  // STEP 3: Generate Practice Round (4 unique related questions)
  startPracticeRound: async function() {
    ALTA_APP.goToLearnStep(3);
    const listContainer = document.getElementById("learningPathTasksList");
    if (listContainer) {
      listContainer.innerHTML = '<div class="glass-panel p-6 text-xs text-cyan-300">Generating 4 related Practice Round questions targeting your weak points...</div>';
    }

    const res = await ALTA_API_CLIENT.ai.generatePracticeRound(
      this.currentProblem.id,
      this.sessionId,
      this.language,
      this.weakPoints
    );
    if (!res.ok) {
      if (listContainer) {
        listContainer.innerHTML = `
          <div class="glass-panel p-6 border border-rose-500/40 bg-rose-950/20 space-y-3">
            <p class="text-xs text-rose-300">${res.error}</p>
            <button onclick="ALTA_AI.startPracticeRound()" class="px-4 py-2 rounded-lg text-xs font-bold bg-cyan-500 text-slate-950">Retry Generating 4 Questions</button>
          </div>`;
      }
      return;
    }
    this.sessionId = res.data.sessionId || this.sessionId;
    this.currentRound = res.data;
    this.isOriginalUnlocked = false;
    this.renderLearningPath();
  },

  renderLearningPath: function() {
    const listContainer = document.getElementById("learningPathTasksList");
    if (!listContainer) return;

    if (!this.currentRound || !this.currentRound.questions || !this.currentRound.questions.length) {
      listContainer.innerHTML = `
        <div class="glass-panel p-6 text-center space-y-3">
          <p class="text-xs text-slate-300">No active Practice Round yet.</p>
          <button onclick="ALTA_AI.startPracticeRound()" class="px-4 py-2 rounded-lg text-xs font-bold bg-cyan-500 text-slate-950">Generate 4 Practice Questions</button>
        </div>`;
      return;
    }

    const r = this.currentRound;
    const passed = r.questions.filter(q => q.status === "completed").length;
    listContainer.innerHTML = `
      <div class="flex items-center justify-between text-xs text-slate-300 mb-3">
        <span class="font-bold text-cyan-400">Practice Round #${r.roundNumber}</span>
        <span>${passed} / ${r.questions.length} Passed (All 4 required to unlock original problem)</span>
      </div>
    ` + r.questions.map((task, idx) => {
      const done = task.status === "completed";
      return `
        <div class="glass-panel p-5 border ${done ? 'border-emerald-500/40 bg-emerald-950/10' : 'border-white/10'}">
          <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
            <div>
              <div class="flex items-center gap-2 mb-1">
                <h4 class="font-bold text-slate-100">${done ? '✓' : `0${idx + 1}.`} ${task.title}</h4>
                <span class="text-[10px] px-2 py-0.5 rounded-full bg-cyan-500/20 text-cyan-300">${task.difficulty}</span>
              </div>
              <p class="text-xs text-slate-400 mb-1">${task.description}</p>
              <span class="text-[11px] text-slate-400">Skill: <strong class="text-slate-200">${task.skill}</strong></span>
            </div>
            <button onclick="ALTA_AI.openTaskWorkspace(${idx})"
              class="px-4 py-2 text-xs font-semibold rounded-lg ${done ? 'bg-slate-800 text-slate-300' : 'bg-cyan-500 text-slate-950'}">
              ${done ? 'Review' : 'Solve'}
            </button>
          </div>
        </div>`;
    }).join("");
  },

  openTaskWorkspace: function(taskIdx) {
    if (!this.currentRound || !this.currentRound.questions[taskIdx]) return;
    this.currentTaskIndex = taskIdx;
    const task = this.currentRound.questions[taskIdx];
    document.getElementById("workspaceTaskTitle").textContent = task.title;
    document.getElementById("workspaceTaskSkill").textContent = task.skill;
    document.getElementById("workspaceTaskDesc").textContent = task.description;
    document.getElementById("workspaceCodeEditor").value = task.starterCode || "";
    this.updateEditorLineNumbers();
    ALTA_APP.goToLearnStep(4);
  },

  runTaskCode: async function() {
    await this.submitTaskCode(false);
  },

  submitTaskCode: async function() {
    const task = this.currentRound?.questions?.[this.currentTaskIndex];
    const consoleBox = document.getElementById("workspaceConsoleOutput");
    if (!task || !consoleBox) return;

    const code = document.getElementById("workspaceCodeEditor").value;
    consoleBox.innerHTML = '<span class="text-cyan-400">Running public + hidden tests on server...</span>';

    const res = await ALTA_API_CLIENT.runner.executePracticeTask(code, this.language, task.id, this.sessionId);
    if (!res.ok) {
      consoleBox.innerHTML = `<div class="text-rose-400">${res.error}</div>`;
      return;
    }

    const d = res.data;
    consoleBox.innerHTML = (d.testResults || []).map(t =>
      `<div class="${t.passed ? 'text-emerald-400' : 'text-rose-400'} font-mono mb-1">${t.passed ? '✓' : '✗'} Test ${t.testCaseIndex}${t.isHidden ? ' (Hidden)' : ''}: ${t.error || t.actual}</div>`
    ).join("") + `<div class="text-[11px] text-slate-400 mt-2">Mode: ${d.executionMode} | Passed: ${d.passedTests}/${d.totalTests}</div>`;

    if (d.allPassed) {
      task.status = "completed";
    }
    if (d.unlockStatus) {
      this.isOriginalUnlocked = Boolean(d.unlockStatus.unlocked);
    }
    this.renderUnlockScreen();
  },

  // STEP 5: Unlock Status
  renderUnlockScreen: function() {
    const heading = document.getElementById("unlockStatusHeading");
    const ratio = document.getElementById("unlockTasksRatio");
    const unlockBtn = document.getElementById("unlockOriginalBtn");
    const listBox = document.getElementById("unlockChecklistContainer");

    const qs = this.currentRound?.questions || [];
    const passed = qs.filter(q => q.status === "completed").length;
    if (ratio) ratio.textContent = `${passed} / 4`;
    if (listBox && qs.length) {
      listBox.innerHTML = qs.map((q, i) => `
        <div class="flex items-center justify-between text-slate-200">
          <span>${q.status === 'completed' ? '✓' : '○'} Q${i + 1}: ${q.title}</span>
          <span class="${q.status === 'completed' ? 'text-emerald-400' : 'text-amber-400'} font-bold">${q.status === 'completed' ? 'Passed' : 'Pending'}</span>
        </div>`).join("");
    }

    if (this.isOriginalUnlocked) {
      if (heading) heading.innerHTML = '<span class="text-emerald-400">Original Problem Unlocked!</span>';
      if (unlockBtn) {
        unlockBtn.removeAttribute("disabled");
        unlockBtn.className = "w-full py-3.5 rounded-xl font-bold text-xs bg-gradient-to-r from-emerald-500 to-cyan-500 text-slate-950";
      }
    } else {
      if (heading) heading.innerHTML = '<span class="text-amber-400">Pass All 4 Practice Questions First</span>';
      if (unlockBtn) {
        unlockBtn.setAttribute("disabled", "true");
        unlockBtn.className = "w-full py-3.5 rounded-xl font-bold text-xs bg-slate-800 text-slate-500 cursor-not-allowed";
      }
    }
  },

  // STEP 6: Original Problem Workspace
  setupOriginalProblemSolving: async function() {
    const titleEl = document.getElementById("originalProblemHeading");
    const descEl = document.getElementById("originalProblemDesc");
    const editor = document.getElementById("originalCodeEditor");
    if (this.currentProblem) {
      if (titleEl) titleEl.textContent = `Original Problem: ${this.currentProblem.title}`;
      if (descEl) descEl.textContent = this.currentProblem.description;
    }

    const res = await ALTA_API_CLIENT.problems.get(this.currentProblem?.id || "two-sum");
    if (res.ok) {
      this.currentProblem = res.data;
      if (res.data.state) this.syncStateFromServer(res.data.state);
      const stub = res.data.starterCode?.[this.language] || res.data.starterCode?.python || "# Build your logic here\n";
      if (editor && (!editor.value.trim() || editor.value.includes("Starter stub"))) {
        editor.value = stub;
      }
    }
    this.updateEditorLineNumbers("originalCodeEditor", "originalLineNumbers");
    this.renderHintsContainer();
    this.renderSolutionAndWalkthroughControls();
    if (this.lastScore) this.renderScoreBreakdown(this.lastScore);
  },

  unlockNextHint: async function() {
    const nextStage = this.hintsUnlocked + 1;
    if (nextStage > 5) return;
    const editor = document.getElementById("originalCodeEditor");
    const res = await ALTA_API_CLIENT.ai.requestProgressiveHint(
      this.currentProblem.id,
      nextStage,
      editor ? editor.value : "",
      this.sessionId
    );
    if (!res.ok) {
      this._showStatusNotice("originalHintsContainer", res.error, "error", true);
      return;
    }
    this.hintsUnlocked = nextStage;
    const container = document.getElementById("originalHintsContainer");
    if (container) {
      const box = document.createElement("div");
      box.className = "p-3.5 rounded-xl border border-white/10 bg-slate-900/80 mb-3";
      box.innerHTML = `
        <div class="text-xs font-bold text-cyan-400 mb-1">Stage ${res.data.stage}: ${res.data.type}</div>
        <p class="text-xs text-slate-300 whitespace-pre-wrap font-mono">${res.data.content}</p>`;
      container.appendChild(box);
    }
    this.renderHintsContainer();
  },

  renderHintsContainer: function() {
    const btn = document.getElementById("unlockHintBtn");
    if (!btn) return;
    const nextStage = this.hintsUnlocked + 1;
    if (nextStage > 5) {
      btn.textContent = "All Hints Revealed";
      btn.setAttribute("disabled", "true");
    } else if (nextStage === 5 && !this.isSolutionUnlocked) {
      btn.textContent = "🔒 Stage 5 (Full Solution) unlocks at 60%";
      btn.setAttribute("disabled", "true");
    } else {
      btn.removeAttribute("disabled");
      btn.textContent = nextStage === 5 ? "Unlock Stage 5: Full Solution" : `Unlock Stage ${nextStage} Hint`;
    }
  },

  runOriginalCode: function() {
    this.submitOriginalSolution();
  },

  submitOriginalSolution: async function() {
    const consoleBox = document.getElementById("originalConsoleOutput");
    const code = document.getElementById("originalCodeEditor")?.value || "";
    if (!consoleBox) return;

    consoleBox.innerHTML = '<span class="text-cyan-400">Scoring approach (40), logic & edge cases (30), and tests (30) on server...</span>';
    const res = await ALTA_API_CLIENT.runner.submitOriginalProblem(
      code,
      this.language,
      this.currentProblem.id,
      this.sessionId,
      this.hintsUnlocked
    );

    if (!res.ok) {
      consoleBox.innerHTML = `<div class="text-rose-400">${res.error}</div>`;
      return;
    }

    const d = res.data;
    this.isSolutionUnlocked = Boolean(d.solutionUnlocked);
    this.isOriginalUnlocked = Boolean(d.problemUnlocked);
    this.walkthroughAvailable = Boolean(d.walkthroughAvailable);
    if (d.failedRoundsCount !== undefined) this.failedRoundsCount = d.failedRoundsCount;
    this.lastScore = d.score;

    consoleBox.innerHTML = (d.testResults || []).map(t =>
      `<div class="${t.passed ? 'text-emerald-400' : 'text-rose-400'} font-mono mb-1">${t.passed ? '✓' : '✗'} Test ${t.testCaseIndex}${t.isHidden ? ' (Hidden)' : ''}: ${t.error || t.actual}</div>`
    ).join("");

    this.renderScoreBreakdown(d.score, d.nextRound, d.retryRoundRequired, d.nextRoundError);
    this.renderHintsContainer();
    this.renderSolutionAndWalkthroughControls();

    if (d.nextRound) {
      this.currentRound = d.nextRound;
      this.renderLearningPath();
    }
  },

  renderScoreBreakdown: function(score, nextRound = null, retryRoundRequired = false, nextRoundError = "") {
    const box = document.getElementById("originalScoreBreakdown");
    if (!box || !score) return;
    box.classList.remove("hidden");
    const passed = score.totalScore >= 60;
    box.innerHTML = `
      <div class="p-4 rounded-xl border ${passed ? 'border-emerald-500/40 bg-emerald-950/20' : 'border-amber-500/40 bg-amber-950/20'} space-y-2 text-xs">
        <div class="flex items-center justify-between font-bold">
          <span class="${passed ? 'text-emerald-400' : 'text-amber-300'}">${passed ? 'Solution Unlocked (>= 60%)' : 'Score Below 60% — New Practice Round Required'}</span>
          <span class="text-base text-white">${score.totalScore}%</span>
        </div>
        <div class="grid grid-cols-3 gap-2 text-[11px] text-slate-300">
          <div>Approach: <strong>${score.approachScore}/40</strong></div>
          <div>Logic/Edges: <strong>${score.logicScore}/30</strong></div>
          <div>Tests: <strong>${score.testsScore}/30</strong></div>
        </div>
        <div class="space-y-1 pt-1 border-t border-white/10">
          ${(score.checkpoints || []).map(cp => `
            <div class="text-[11px] ${cp.met ? 'text-emerald-300' : 'text-rose-300'}">
              ${cp.met ? '✓' : '✗'} [${cp.category}] ${cp.label}
            </div>`).join("")}
        </div>
        ${nextRound ? `<button onclick="ALTA_APP.goToLearnStep(3); ALTA_AI.renderLearningPath();" class="mt-2 px-3 py-1.5 rounded-lg bg-cyan-500 text-slate-950 font-bold">Start Round #${nextRound.roundNumber} (4 New Questions)</button>` : ''}
        ${retryRoundRequired ? `<div class="text-rose-300 mt-1">${nextRoundError || 'Failed to create next round.'} <button onclick="ALTA_AI.startPracticeRound()" class="underline font-bold">Retry Round</button></div>` : ''}
      </div>`;
  },

  renderSolutionAndWalkthroughControls: function() {
    const solBtn = document.getElementById("referenceSolutionBtn");
    const wtBtn = document.getElementById("walkthroughBtn");
    if (solBtn) {
      if (this.isSolutionUnlocked) {
        solBtn.removeAttribute("disabled");
        solBtn.textContent = "View Reference Solution";
      } else {
        solBtn.setAttribute("disabled", "true");
        solBtn.textContent = "🔒 Reference Solution (Unlocks at 60%)";
      }
    }
    if (wtBtn) {
      if (this.walkthroughAvailable) {
        wtBtn.classList.remove("hidden");
      } else {
        wtBtn.classList.add("hidden");
      }
    }
  },

  viewReferenceSolution: async function() {
    const box = document.getElementById("referenceSolutionBox");
    if (!box) return;
    const res = await ALTA_API_CLIENT.problems.getSolution(this.currentProblem.id, this.language);
    box.classList.remove("hidden");
    if (!res.ok) {
      box.textContent = res.error;
      return;
    }
    box.textContent = res.data.referenceSolution;
  },

  viewWalkthrough: async function() {
    const box = document.getElementById("walkthroughBox");
    if (!box) return;
    const res = await ALTA_API_CLIENT.problems.getWalkthrough(this.currentProblem.id);
    box.classList.remove("hidden");
    if (!res.ok) {
      box.textContent = res.error;
      return;
    }
    box.innerHTML = `<div class="font-bold text-cyan-400 mb-1">${res.data.title} (No Full Code)</div>` +
      res.data.steps.map(s => `<div class="mb-1">• ${s}</div>`).join("");
  },

  _showStatusNotice: function(id, msg, type = "info", append = false) {
    const el = document.getElementById(id);
    if (!el) return;
    const html = `<div class="p-3 rounded-xl text-xs border ${type === 'error' ? 'border-rose-500/40 bg-rose-950/20 text-rose-300' : 'border-cyan-500/30 bg-cyan-950/20 text-cyan-200'}">${msg}</div>`;
    if (append) el.insertAdjacentHTML("beforeend", html);
    else el.innerHTML = html;
  },

  appendAIMessage: function(text) {
    const chatContainer = document.getElementById("diagnosticChatContainer");
    if (!chatContainer) return;
    const msgRow = document.createElement("div");
    msgRow.className = "flex items-start gap-3";
    msgRow.innerHTML = `
      <div class="w-8 h-8 rounded-full bg-gradient-to-tr from-cyan-500 to-purple-600 flex items-center justify-center text-xs font-bold text-white shrink-0">AI</div>
      <div class="glass-panel p-4 max-w-[85%] rounded-2xl border-cyan-500/20 bg-slate-900/60">
        <p class="text-xs font-bold text-cyan-400 mb-1">ALTA Logic Coach</p>
        <p class="text-sm text-slate-200 leading-relaxed"></p>
      </div>`;
    msgRow.querySelector("p.text-sm").textContent = text;
    chatContainer.appendChild(msgRow);
    chatContainer.scrollTop = chatContainer.scrollHeight;
  },

  appendUserMessage: function(text) {
    const chatContainer = document.getElementById("diagnosticChatContainer");
    if (!chatContainer) return;
    const msgRow = document.createElement("div");
    msgRow.className = "flex items-start gap-3 justify-end";
    msgRow.innerHTML = `
      <div class="glass-panel p-4 max-w-[85%] rounded-2xl border-purple-500/30 bg-purple-950/30">
        <p class="text-xs font-bold text-purple-400 mb-1 text-right">You</p>
        <p class="text-sm text-slate-200 leading-relaxed"></p>
      </div>`;
    msgRow.querySelector("p.text-sm").textContent = text;
    chatContainer.appendChild(msgRow);
    chatContainer.scrollTop = chatContainer.scrollHeight;
  },

  updateEditorLineNumbers: function(editorId = "workspaceCodeEditor", lineNumbersId = "workspaceLineNumbers") {
    const editor = document.getElementById(editorId);
    const lineNumbers = document.getElementById(lineNumbersId);
    if (!editor || !lineNumbers) return;
    const lines = editor.value.split("\n").length;
    lineNumbers.innerHTML = Array.from({ length: Math.max(lines, 12) }, (_, i) => i + 1).join("<br>");
  },

  // Global AI Assistant Orb
  setupGlobalAssistant: function() {
    const orb = document.getElementById("globalAiOrb");
    const panel = document.getElementById("globalAiPanel");
    const closeBtn = document.getElementById("closeAiPanelBtn");
    const sendBtn = document.getElementById("sendAiPromptBtn");
    const input = document.getElementById("globalAiInput");
    if (orb && panel) orb.onclick = () => panel.classList.toggle("hidden");
    if (closeBtn && panel) closeBtn.onclick = () => panel.classList.add("hidden");
    if (sendBtn && input) {
      sendBtn.onclick = () => this.handleGlobalAiMessage();
      input.onkeydown = (e) => { if (e.key === "Enter") this.handleGlobalAiMessage(); };
    }
  },

  handleGlobalAiMessage: function(customPrompt) {
    const input = document.getElementById("globalAiInput");
    const prompt = customPrompt || (input ? input.value.trim() : "");
    if (!prompt) return;
    if (input) input.value = "";
    const chatBox = document.getElementById("globalAiChatHistory");
    if (!chatBox) return;
    const uMsg = document.createElement("div");
    uMsg.className = "text-right mb-2";
    uMsg.innerHTML = '<span class="inline-block bg-purple-600/30 border border-purple-500/30 text-slate-200 text-xs rounded-xl px-3 py-1.5"></span>';
    uMsg.querySelector("span").textContent = prompt;
    chatBox.appendChild(uMsg);
    const aiMsg = document.createElement("div");
    aiMsg.className = "text-left mb-2";
    aiMsg.innerHTML = '<div class="inline-block bg-slate-800/80 border border-cyan-500/30 text-slate-200 text-xs rounded-xl p-2.5 max-w-[90%]">Use the Logic Discussion step to analyze your approach with the live AI mentor. Full solutions stay locked until you score at least 60%.</div>';
    chatBox.appendChild(aiMsg);
    chatBox.scrollTop = chatBox.scrollHeight;
  }
};

if (typeof window !== "undefined") {
  window.ALTA_AI = ALTA_AI;
}
