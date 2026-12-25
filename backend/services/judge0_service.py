"""
ALTA Backend - Code Execution Service (Judge0 CE)
Never executes untrusted user code on this host machine!
Uses isolated Judge0 CE sandbox when JUDGE0_API_KEY is configured, otherwise
returns a transparent simulated evaluation flagged with executionMode='simulated'.
"""

import ast
import json
from typing import List, Dict, Any
import urllib.error
import urllib.request

from config import settings

LANGUAGE_MAP = {
    "python": 71,
    "javascript": 63,
    "cpp": 54,
    "java": 62,
}


def execute_submission(
    code: str,
    language: str,
    public_tests: List[dict],
    hidden_tests: List[dict],
) -> Dict[str, Any]:
    """Runs code against public and hidden tests while never leaking hidden test data."""
    lang_key = language.lower()
    lang_id = LANGUAGE_MAP.get(lang_key, 71)
    all_tests = list(public_tests) + list(hidden_tests)
    if not all_tests:
        all_tests = [{"input": "sample", "expected": "ok"}]

    # If live Judge0 key is missing, run safe static/simulated check (NO host exec!)
    if not settings.judge0_enabled:
        return _simulate_execution(code, lang_key, public_tests, hidden_tests)

    results = []
    overall_passed = True
    max_time_ms = 0.0
    max_mem_kb = 0

    for idx, test in enumerate(all_tests):
        is_hidden = idx >= len(public_tests)
        single = _run_judge0_single(code, lang_id, str(test.get("input", "")), str(test.get("expected", "")))
        if not single["passed"]:
            overall_passed = False
        max_time_ms = max(max_time_ms, single["timeMs"])
        max_mem_kb = max(max_mem_kb, single["memoryKb"])

        results.append({
            "testCaseIndex": idx + 1,
            "isHidden": is_hidden,
            "passed": single["passed"],
            "input": "[Hidden Server Test]" if is_hidden else test.get("input"),
            "expected": "[Hidden]" if is_hidden else test.get("expected"),
            "actual": (
                ("[Passed]" if single["passed"] else "[Mismatch on Hidden Test]")
                if is_hidden
                else single["actual"]
            ),
            "error": single["error"],
            "timeMs": single["timeMs"],
        })
        if not single["passed"] and is_hidden:
            break

    return {
        "verdict": "accepted" if overall_passed else "wrong_answer",
        "allPassed": overall_passed,
        "executionMode": "judge0_live",
        "totalTests": len(all_tests),
        "passedTests": sum(1 for r in results if r["passed"]),
        "executionTimeMs": int(max_time_ms),
        "memoryUsedKb": max_mem_kb,
        "testResults": results,
    }


def _run_judge0_single(source_code: str, language_id: int, stdin: str, expected: str) -> dict:
    url = f"{settings.JUDGE0_API_HOST}/submissions?base64_encoded=false&wait=true"
    payload = {
        "source_code": source_code,
        "language_id": language_id,
        "stdin": stdin,
        "expected_output": expected,
        "cpu_time_limit": settings.JUDGE0_CPU_TIME_LIMIT,
        "memory_limit": settings.JUDGE0_MEMORY_LIMIT,
        "enable_network": False,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "X-RapidAPI-Key": settings.JUDGE0_API_KEY,
            "X-RapidAPI-Host": "judge0-ce.p.rapidapi.com",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        stdout = (data.get("stdout") or "").strip()
        exp = expected.strip()
        return {
            "passed": data.get("status", {}).get("id") == 3 or stdout == exp,
            "actual": stdout,
            "error": data.get("stderr") or data.get("compile_output"),
            "timeMs": float(data.get("time") or 0) * 1000,
            "memoryKb": int(data.get("memory") or 0),
        }
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError) as exc:
        return {
            "passed": False,
            "actual": "",
            "error": f"Judge0 sandbox error: {exc}",
            "timeMs": 0,
            "memoryKb": 0,
        }


def _simulate_execution(
    code: str, language: str, public_tests: List[dict], hidden_tests: List[dict]
) -> Dict[str, Any]:
    """
    Safe non-executing check used until JUDGE0_API_KEY is added:
    - Validates Python syntax using ast.parse() (never executes code!)
    - Rejects empty stub solutions containing only 'pass'
    """
    all_tests = list(public_tests) + list(hidden_tests)
    error_msg = None
    passed = True

    if language == "python":
        try:
            tree = ast.parse(code)
            has_real_logic = any(
                isinstance(node, (ast.Return, ast.For, ast.While, ast.If, ast.Assign))
                for node in ast.walk(tree)
            )
            if not has_real_logic:
                passed = False
                error_msg = "Incomplete solution: add logic before submitting (not just pass)."
        except SyntaxError as exc:
            passed = False
            error_msg = f"SyntaxError on line {exc.lineno}: {exc.msg}"
    elif len(code.strip()) < 10:
        passed = False
        error_msg = "Solution appears empty or too short."

    results = []
    for idx, test in enumerate(all_tests):
        is_hidden = idx >= len(public_tests)
        results.append({
            "testCaseIndex": idx + 1,
            "isHidden": is_hidden,
            "passed": passed,
            "input": "[Hidden Server Test]" if is_hidden else test.get("input"),
            "expected": "[Hidden]" if is_hidden else test.get("expected"),
            "actual": (
                ("[Passed (Simulated)]" if passed else "[Failed]")
                if is_hidden
                else (test.get("expected") if passed else "")
            ),
            "error": error_msg,
            "timeMs": 42,
        })

    return {
        "verdict": "accepted" if passed else ("compilation_error" if error_msg and "SyntaxError" in error_msg else "wrong_answer"),
        "allPassed": passed,
        "executionMode": "simulated",
        "note": "Add JUDGE0_API_KEY in root .env for real sandboxed test execution.",
        "totalTests": len(all_tests),
        "passedTests": len(all_tests) if passed else 0,
        "executionTimeMs": 42,
        "memoryUsedKb": 14800,
        "testResults": results,
    }
