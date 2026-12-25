"""
ALTA Backend - Fail-Closed Gemini AI Service
- NO Stage 5 reference solutions or mock unlocks live in this file.
- Every AI call validates its JSON schema strictly and raises GeminiServiceError
  on failure, timeout, or invalid output so callers fail closed (nothing unlocks).
"""

import json
import re
import time
from typing import Any, Dict, List, Optional
import urllib.error
import urllib.request

from config import settings

RETRYABLE_HTTP_CODES = {429, 500, 502, 503, 504}
FALLBACK_MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]


class GeminiServiceError(RuntimeError):
    """Raised when Gemini fails, times out, or returns invalid/incomplete JSON."""


HINT_STAGES = [
    {"stage": 1, "type": "Conceptual Hint", "guidance": "Focus on the mental model and invariant only."},
    {"stage": 2, "type": "Directional Hint", "guidance": "Suggest a category of approach or data structure without giving code."},
    {"stage": 3, "type": "Logic Hint", "guidance": "Explain the key state transition or comparison rule at a high level."},
    {"stage": 4, "type": "Pseudocode Hint", "guidance": "Provide high-level numbered steps without exact code syntax."},
]


def _extract_json(text: str) -> dict:
    """Strictly parses a JSON object from Gemini output; raises GeminiServiceError if invalid."""
    cleaned = (text or "").strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        brace_match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not brace_match:
            raise GeminiServiceError("Gemini returned non-JSON output.")
        try:
            parsed = json.loads(brace_match.group(0))
        except json.JSONDecodeError as exc:
            raise GeminiServiceError("Gemini returned malformed JSON.") from exc
    if not isinstance(parsed, dict):
        raise GeminiServiceError("Gemini JSON root must be an object.")
    return parsed


def _candidate_models() -> List[str]:
    models = [settings.GEMINI_MODEL]
    for m in FALLBACK_MODELS:
        if m not in models:
            models.append(m)
    return models


def _call_gemini_once(
    model_name: str, payload: Dict[str, Any], timeout: int = 20
) -> str:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model_name}:generateContent?key={settings.GEMINI_API_KEY}"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    candidates = data.get("candidates") or []
    if not candidates:
        raise GeminiServiceError(f"Gemini ({model_name}) returned no candidates.")
    parts = candidates[0].get("content", {}).get("parts") or []
    text = "".join(part.get("text", "") for part in parts).strip()
    if not text:
        raise GeminiServiceError(f"Gemini ({model_name}) returned empty output.")
    return text


def _call_gemini(
    prompt: str,
    system_instruction: str = "",
    timeout: int = 20,
    max_retries_per_model: int = 2,
) -> str:
    """
    Calls Gemini generateContent REST API with automatic retry (exponential backoff)
    and fast model fallback on transient spikes (429/500/502/503/504/timeout).
    Remains strictly FAIL-CLOSED: if all attempts fail, raises GeminiServiceError.
    """
    if not settings.gemini_enabled:
        raise GeminiServiceError("GEMINI_API_KEY is not configured on the server.")

    payload: Dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.35,
            "responseMimeType": "application/json",
        },
    }
    if system_instruction:
        payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

    last_error: Optional[Exception] = None
    for model_name in _candidate_models():
        for attempt in range(max_retries_per_model):
            try:
                return _call_gemini_once(model_name, payload, timeout=timeout)
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="ignore")[:240]
                last_error = GeminiServiceError(f"Gemini ({model_name}) HTTP {exc.code}: {detail}")
                if exc.code == 404:
                    # Retired/missing model -> try next fallback model immediately
                    break
                if exc.code not in RETRYABLE_HTTP_CODES:
                    # Permanent client error (400/401/403) -> fail closed immediately
                    raise last_error from exc
            except (urllib.error.URLError, TimeoutError, ValueError) as exc:
                last_error = GeminiServiceError(f"Gemini ({model_name}) request failed: {exc}")
            except GeminiServiceError as exc:
                last_error = exc

            if attempt < max_retries_per_model - 1:
                time.sleep(0.7 * (2 ** attempt))

    raise last_error or GeminiServiceError("Gemini request failed after retries.")


def _normalize_sig(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def validate_practice_question(
    task: dict, seen_titles: set, seen_signatures: set
) -> Optional[str]:
    """Returns None if valid and unique; otherwise returns the rejection reason."""
    if not isinstance(task, dict):
        return "Question must be an object."
    for field in ("title", "description", "starterCode", "conceptSignature"):
        val = task.get(field)
        if not isinstance(val, str) or not val.strip():
            return f"Missing or empty field: {field}"

    title_norm = _normalize_sig(task["title"])
    sig_norm = _normalize_sig(task["conceptSignature"])
    if not title_norm or not sig_norm:
        return "Invalid title or conceptSignature."
    if title_norm in seen_titles or sig_norm in seen_signatures:
        return f"Duplicate/repeated question detected: {task['title']}"

    pub = task.get("publicTestCases")
    hid = task.get("hiddenTestCases")
    if not isinstance(pub, list) or len(pub) < 1:
        return "At least 1 public test case is required."
    if not isinstance(hid, list) or len(hid) < 1:
        return "At least 1 hidden test case is required."
    for tc in list(pub) + list(hid):
        if not isinstance(tc, dict) or "input" not in tc or "expected" not in tc:
            return "Each test case must include 'input' and 'expected'."
    return None


def generate_diagnostic(
    problem_title: str,
    problem_description: str,
    user_history: List[dict],
    step: int = 1,
    finalize: bool = False,
) -> dict:
    """
    Soft ~5-minute logic discussion (no forced timer).
    Asks what the user thought, why, and where they got stuck.
    Identifies weak points and NEVER reveals the solution.
    """
    system_prompt = (
        "You are ALTA's Socratic Logic Coach. Guide a beginner through a ~5-minute "
        "logic discussion. Ask what they thought, why they chose that idea, and where "
        "they got stuck. Identify specific weak points in their thinking. "
        "CRITICAL RULE: NEVER reveal the solution, final algorithm trick, or code. "
        "Return STRICT JSON:\n"
        "{\n"
        '  "aiPrompt": "One clear guiding question or reflection",\n'
        '  "suggestedAnswers": ["choice 1", "choice 2", "choice 3"],\n'
        '  "detectedCognitiveGap": "single short gap or null",\n'
        '  "weakPoints": ["weak point 1", "weak point 2"],\n'
        '  "chatSummary": "concise summary of user thought process so far"\n'
        "}"
    )
    user_prompt = (
        f"Problem Title: {problem_title}\n"
        f"Problem Description: {problem_description}\n"
        f"Discussion Turn: {step}\n"
        f"Finalize summary now: {finalize}\n"
        f"Conversation History: {json.dumps(user_history)}\n"
        "Respond with JSON only."
    )

    raw = _call_gemini(user_prompt, system_instruction=system_prompt)
    parsed = _extract_json(raw)

    ai_prompt = parsed.get("aiPrompt")
    weak_points = parsed.get("weakPoints")
    chat_summary = parsed.get("chatSummary")
    if not isinstance(ai_prompt, str) or not ai_prompt.strip():
        raise GeminiServiceError("Invalid diagnostic response: missing aiPrompt.")
    if not isinstance(weak_points, list):
        weak_points = []
    weak_points = [str(w).strip() for w in weak_points if str(w).strip()]
    if not isinstance(chat_summary, str):
        chat_summary = ""

    suggested = parsed.get("suggestedAnswers")
    if not isinstance(suggested, list):
        suggested = []
    suggested = [str(s).strip() for s in suggested if str(s).strip()][:3]

    return {
        "aiPrompt": ai_prompt.strip(),
        "suggestedAnswers": suggested,
        "detectedCognitiveGap": parsed.get("detectedCognitiveGap"),
        "weakPoints": weak_points,
        "chatSummary": chat_summary.strip(),
        "source": "gemini",
    }


def generate_practice_round(
    problem_title: str,
    problem_description: str,
    weak_points: List[str],
    language: str,
    previous_titles: List[str],
    previous_signatures: List[str],
    round_number: int = 1,
) -> List[dict]:
    """
    Generates EXACTLY 4 related basic-to-moderate coding questions targeting weak_points.
    Rejects duplicates/repeats against all prior rounds and fails closed if < 4 valid questions.
    """
    system_prompt = (
        "You are ALTA's Practice Round Architect. Generate EXACTLY 4 RELATED coding questions "
        "(basic to moderate difficulty) that specifically strengthen the student's weak points.\n"
        "CRITICAL RULES:\n"
        "1. Questions must NOT be sub-parts of the original problem.\n"
        "2. Questions must NOT reveal or spoil the original problem's core logic or solution.\n"
        "3. Every question MUST be distinct and must NOT repeat any previously used title or conceptSignature.\n"
        "4. Include at least 1 public test case and at least 1 hidden test case per question.\n"
        "Return STRICT JSON ONLY:\n"
        "{\n"
        '  "questions": [\n'
        "    {\n"
        '      "title": "Unique short title",\n'
        '      "conceptSignature": "unique-lowercase-concept-slug",\n'
        '      "targetSkill": "Skill practiced",\n'
        '      "difficulty": "basic|moderate",\n'
        '      "description": "Clear standalone problem statement",\n'
        '      "starterCode": "minimal empty function stub (no solution)",\n'
        '      "publicTestCases": [{"input": "...", "expected": "..."}],\n'
        '      "hiddenTestCases": [{"input": "...", "expected": "..."}]\n'
        "    }\n"
        "  ]\n"
        "}"
    )
    user_prompt = (
        f"Original Problem: {problem_title}\n"
        f"Original Description: {problem_description}\n"
        f"Round Number: {round_number}\n"
        f"Preferred Language: {language}\n"
        f"Target Weak Points: {json.dumps(weak_points or ['general algorithmic decomposition'])}\n"
        f"FORBIDDEN Previously Used Titles: {json.dumps(previous_titles)}\n"
        f"FORBIDDEN Previously Used Concept Signatures: {json.dumps(previous_signatures)}\n"
        "Return EXACTLY 4 unique questions in JSON."
    )

    raw = _call_gemini(user_prompt, system_instruction=system_prompt)
    parsed = _extract_json(raw)
    questions = parsed.get("questions")
    if not isinstance(questions, list) or len(questions) < 4:
        raise GeminiServiceError("Gemini did not return 4 practice round questions.")

    seen_titles = {_normalize_sig(t) for t in previous_titles if t}
    seen_sigs = {_normalize_sig(s) for s in previous_signatures if s}

    validated: List[dict] = []
    for q in questions:
        err = validate_practice_question(q, seen_titles, seen_sigs)
        if err is not None:
            continue
        seen_titles.add(_normalize_sig(q["title"]))
        seen_sigs.add(_normalize_sig(q["conceptSignature"]))
        validated.append({
            "title": q["title"].strip(),
            "conceptSignature": _normalize_sig(q["conceptSignature"]).replace(" ", "-"),
            "targetSkill": str(q.get("targetSkill") or "Logic Building").strip(),
            "difficulty": str(q.get("difficulty") or "basic").strip().lower(),
            "description": q["description"].strip(),
            "starterCode": q["starterCode"],
            "publicTestCases": q["publicTestCases"],
            "hiddenTestCases": q["hiddenTestCases"],
        })
        if len(validated) == 4:
            break

    if len(validated) < 4:
        raise GeminiServiceError(
            f"Only {len(validated)} of 4 required unique, valid questions were returned by Gemini."
        )
    return validated


def evaluate_checkpoints(
    problem_title: str,
    problem_description: str,
    language: str,
    user_code: str,
    approach_checkpoints: List[dict],
    logic_checkpoints: List[dict],
) -> dict:
    """
    Asks Gemini to mark each fixed server-side checkpoint as met (true/false).
    Explicitly accepts ANY valid correct approach (not only the reference solution).
    Returns validated results; server calculates all numeric scores.
    """
    all_checkpoints = list(approach_checkpoints) + list(logic_checkpoints)
    expected_ids = {cp["id"] for cp in all_checkpoints}

    system_prompt = (
        "You are ALTA's impartial Logic Evaluator. Mark EVERY provided checkpoint as "
        "met (true) or not met (false) based on the student's code.\n"
        "CRITICAL RULE: Accept ANY valid, correct approach (e.g., brute-force, sorting + "
        "two pointers, hash map, DP, recursion, etc.) as long as it genuinely satisfies the checkpoint. "
        "Do NOT require matching one specific reference implementation.\n"
        "Return STRICT JSON ONLY:\n"
        "{\n"
        '  "checkpoints": [{"id": "<checkpoint_id>", "met": true, "reason": "short justification"}],\n'
        '  "weakPoints": ["concrete weak point to practice if any checkpoint is false"]\n'
        "}"
    )
    user_prompt = (
        f"Problem: {problem_title}\n"
        f"Description: {problem_description}\n"
        f"Language: {language}\n"
        f"Student Code:\n{user_code}\n\n"
        f"Checkpoints to evaluate:\n{json.dumps(all_checkpoints)}\n"
        "Evaluate every checkpoint ID exactly once. Return JSON only."
    )

    raw = _call_gemini(user_prompt, system_instruction=system_prompt)
    parsed = _extract_json(raw)
    items = parsed.get("checkpoints")
    if not isinstance(items, list):
        raise GeminiServiceError("Gemini evaluation missing 'checkpoints' list.")

    by_id: Dict[str, dict] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        cid = item.get("id")
        met = item.get("met")
        if cid in expected_ids and isinstance(met, bool):
            by_id[cid] = {
                "id": cid,
                "met": met,
                "reason": str(item.get("reason") or "").strip(),
            }

    if set(by_id.keys()) != expected_ids:
        missing = sorted(expected_ids - set(by_id.keys()))
        raise GeminiServiceError(f"Gemini evaluation incomplete; missing checkpoints: {missing}")

    weak_points = parsed.get("weakPoints")
    if not isinstance(weak_points, list):
        weak_points = []
    weak_points = [str(w).strip() for w in weak_points if str(w).strip()]

    return {"checkpoints": by_id, "weakPoints": weak_points}


def generate_progressive_hint(problem_title: str, stage: int, code_attempt: str = "") -> dict:
    """Generates ONLY Hint Stages 1–4. Stage 5 (Full Solution) is handled strictly server-side after >=60%."""
    if stage < 1 or stage > 4:
        raise ValueError("Only hint stages 1–4 are generated via AI hints.")

    meta = HINT_STAGES[stage - 1]
    system_prompt = (
        "You are ALTA's Mentor. Provide ONLY the requested hint stage (1 to 4). "
        "NEVER output full working solution code. Return STRICT JSON: {\"content\": \"...\"}"
    )
    user_prompt = (
        f"Problem: {problem_title}\n"
        f"Hint Stage: {meta['stage']} ({meta['type']}) - {meta['guidance']}\n"
        f"Student attempt:\n{code_attempt[:1200]}\n"
        "Respond with JSON only."
    )
    raw = _call_gemini(user_prompt, system_instruction=system_prompt)
    parsed = _extract_json(raw)
    content = parsed.get("content")
    if not isinstance(content, str) or not content.strip():
        raise GeminiServiceError("Gemini returned empty hint content.")
    return {**meta, "content": content.strip(), "source": "gemini"}


def generate_walkthrough(
    problem_title: str,
    problem_description: str,
    weak_points: List[str],
    latest_attempt_code: str = "",
) -> dict:
    """
    Step-by-step guided walkthrough unlocked ONLY after 3 failed rounds.
    Strictly contains NO full code (rejects fenced code blocks).
    """
    system_prompt = (
        "You are ALTA's Patient Logic Coach. The student has completed 3 failed practice rounds. "
        "Provide a clear, encouraging, step-by-step guided walkthrough explaining the reasoning "
        "in plain English.\n"
        "CRITICAL RULE: Include NO full solution code and NO fenced code blocks (```). "
        "Short variable names or concepts only.\n"
        "Return STRICT JSON:\n"
        '{"title": "...", "steps": ["Step 1: ...", "Step 2: ...", "Step 3: ..."], "reflectionQuestion": "..."}'
    )
    user_prompt = (
        f"Problem: {problem_title}\n"
        f"Description: {problem_description}\n"
        f"Student Weak Points: {json.dumps(weak_points)}\n"
        f"Latest Attempt Snippet:\n{latest_attempt_code[:1000]}\n"
        "Return JSON only."
    )
    raw = _call_gemini(user_prompt, system_instruction=system_prompt)
    parsed = _extract_json(raw)
    steps = parsed.get("steps")
    if not isinstance(steps, list) or len(steps) < 2:
        raise GeminiServiceError("Gemini returned invalid walkthrough steps.")
    cleaned_steps = []
    for s in steps:
        text = str(s).strip()
        # Strip any accidental fenced code blocks so no full code leaks
        text = re.sub(r"```.*?```", "[code omitted — build it yourself!]", text, flags=re.DOTALL)
        if text:
            cleaned_steps.append(text)
    if len(cleaned_steps) < 2:
        raise GeminiServiceError("Walkthrough steps invalid after sanitization.")
    return {
        "title": str(parsed.get("title") or f"Guided Walkthrough: {problem_title}").strip(),
        "steps": cleaned_steps,
        "reflectionQuestion": str(parsed.get("reflectionQuestion") or "Which step feels clearest to try first?").strip(),
        "containsFullCode": False,
        "source": "gemini",
    }
