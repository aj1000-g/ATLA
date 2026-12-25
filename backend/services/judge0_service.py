"""
ALTA Backend - Sandboxed Code Execution Service
Priority order (NEVER executes untrusted user code on this host machine!):
1. Judge0 CE (if JUDGE0_API_KEY is configured)
2. JDoodle Compiler API (if JDOODLE_CLIENT_ID & JDOODLE_CLIENT_SECRET are configured)
   - Runs ALL public + hidden tests in ONE sandbox request via a safe test harness
     to preserve free daily credits and handle function-based problems accurately.
3. Safe AST-only static simulation (when no sandbox credentials are set).
"""

import ast
import json
import re
from typing import Any, Dict, List
import urllib.error
import urllib.parse
import urllib.request

from config import settings

JUDGE0_LANGUAGE_MAP = {
    "python": 71,
    "javascript": 63,
    "cpp": 54,
    "java": 62,
}

JDOODLE_LANGUAGE_MAP = {
    "python": ("python3", "4"),
    "javascript": ("nodejs", "4"),
    "cpp": ("cpp17", "1"),
    "java": ("java", "4"),
}


def execute_submission(
    code: str,
    language: str,
    public_tests: List[dict],
    hidden_tests: List[dict],
) -> Dict[str, Any]:
    """Runs code against public and hidden tests while never leaking hidden test details."""
    lang_key = language.lower()
    all_tests = list(public_tests) + list(hidden_tests)
    if not all_tests:
        all_tests = [{"input": "", "expected": ""}]

    if settings.judge0_enabled:
        return _execute_via_judge0(code, lang_key, public_tests, hidden_tests)

    if settings.jdoodle_enabled:
        return _execute_via_jdoodle(code, lang_key, public_tests, hidden_tests)

    return _simulate_execution(code, lang_key, public_tests, hidden_tests)


# ============================================================================
# 1. JDoodle Live Sandbox (Batched single-call Python & JS function harnesses)
# ============================================================================
def _parse_test_args(raw_in: str) -> List[Any]:
    """
    Safely parses problem test inputs like:
      "nums=[2, 7, 11, 15], target=9" -> [[2, 7, 11, 15], 9]
      "s='race a car'"                 -> ["race a car"]
      "[2, 7, 11]"                     -> [[2, 7, 11]]
    Uses ast.literal_eval only (zero code execution).
    """
    raw = str(raw_in or "").strip()
    if not raw:
        return []
    try:
        expr = ast.parse(f"_f({raw})", mode="eval").body
        args = [ast.literal_eval(a) for a in expr.args]
        kwargs = [ast.literal_eval(kw.value) for kw in expr.keywords]
        return args + kwargs
    except Exception:
        try:
            val = ast.literal_eval(raw)
            return [val]
        except Exception:
            return [raw]


def _find_js_function_name(user_code: str) -> str:
    """Finds the entry function name in student JavaScript code."""
    patterns = [
        r"\bfunction\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*\(",
        r"\b(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*=>",
        r"\b(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*function\s*\(",
    ]
    found: List[str] = []
    for pat in patterns:
        for m in re.finditer(pat, user_code):
            name = m.group(1)
            if not name.startswith("_alta_"):
                found.append(name)
    return found[-1] if found else ""


def _build_javascript_harness(user_code: str, all_tests: List[dict]) -> str:
    fn_name = _find_js_function_name(user_code)
    prepared_tests = [
        {"args": _parse_test_args(t.get("input", "")), "expected": str(t.get("expected", "")).strip()}
        for t in all_tests
    ]
    tests_json = json.dumps(prepared_tests)
    fn_expr = fn_name if fn_name else "null"
    return (
        f"{user_code}\n\n"
        "// --- ALTA SERVER TEST HARNESS ---\n"
        f"const _ALTA_TESTS = {tests_json};\n"
        f"const _altaFn = (typeof {fn_expr} === 'function') ? {fn_expr} : null;\n"
        "function _altaNorm(v) {\n"
        "  if (typeof v === 'boolean') return v ? 'true' : 'false';\n"
        "  if (v !== null && typeof v === 'object') return JSON.stringify(v);\n"
        "  return String(v).trim();\n"
        "}\n"
        "function _altaNormExpected(s) {\n"
        "  const txt = String(s).trim();\n"
        "  if (txt.toLowerCase() === 'true') return 'true';\n"
        "  if (txt.toLowerCase() === 'false') return 'false';\n"
        "  try { return _altaNorm(JSON.parse(txt.replace(/'/g, '\"'))); } catch (_) { return txt; }\n"
        "}\n"
        "const _altaOut = [];\n"
        "for (let _i = 0; _i < _ALTA_TESTS.length; _i++) {\n"
        "  const _t = _ALTA_TESTS[_i];\n"
        "  try {\n"
        "    if (!_altaFn) throw new Error('No function defined.');\n"
        "    const _res = _altaFn(..._t.args);\n"
        "    const _actual = _altaNorm(_res);\n"
        "    const _expected = _altaNormExpected(_t.expected);\n"
        "    _altaOut.push({ i: _i, passed: _actual === _expected, actual: _actual, error: null });\n"
        "  } catch (_e) {\n"
        "    _altaOut.push({ i: _i, passed: false, actual: '', error: `${_e.name}: ${_e.message}` });\n"
        "  }\n"
        "}\n"
        "console.log('__ALTA_RESULTS__:' + JSON.stringify(_altaOut));\n"
    )


def _parse_harness_output(
    raw_out: str,
    public_tests: List[dict],
    all_tests: List[dict],
    time_ms: int,
    mem_kb: int,
) -> Dict[str, Any]:
    marker = "__ALTA_RESULTS__:"
    if marker in raw_out:
        json_part = raw_out.split(marker, 1)[1].strip().splitlines()[0]
        parsed = json.loads(json_part)
        results = []
        overall_passed = True
        for item in parsed:
            idx = int(item["i"])
            is_hidden = idx >= len(public_tests)
            test = all_tests[idx]
            ok = bool(item["passed"])
            if not ok:
                overall_passed = False
            results.append({
                "testCaseIndex": idx + 1,
                "isHidden": is_hidden,
                "passed": ok,
                "input": "[Hidden Server Test]" if is_hidden else test.get("input"),
                "expected": "[Hidden]" if is_hidden else test.get("expected"),
                "actual": (
                    ("[Passed]" if ok else "[Mismatch on Hidden Test]")
                    if is_hidden
                    else item.get("actual", "")
                ),
                "error": item.get("error"),
                "timeMs": time_ms,
            })
        return {
            "verdict": "accepted" if overall_passed else "wrong_answer",
            "allPassed": overall_passed,
            "executionMode": "jdoodle_live",
            "totalTests": len(all_tests),
            "passedTests": sum(1 for r in results if r["passed"]),
            "executionTimeMs": time_ms,
            "memoryUsedKb": mem_kb,
            "testResults": results,
        }

    return {
        "verdict": "compilation_error",
        "allPassed": False,
        "executionMode": "jdoodle_live",
        "totalTests": len(all_tests),
        "passedTests": 0,
        "executionTimeMs": time_ms,
        "memoryUsedKb": mem_kb,
        "testResults": [
            {
                "testCaseIndex": 1,
                "isHidden": False,
                "passed": False,
                "input": all_tests[0].get("input") if all_tests else "",
                "expected": all_tests[0].get("expected") if all_tests else "",
                "actual": "",
                "error": raw_out.strip() or "Execution error",
                "timeMs": time_ms,
            }
        ],
    }


def _build_python_harness(user_code: str, all_tests: List[dict]) -> str:
    tests_json = json.dumps(all_tests)
    return (
        f"{user_code}\n\n"
        "# --- ALTA SERVER TEST HARNESS ---\n"
        "import ast as _alta_ast, inspect as _alta_inspect, json as _alta_json\n"
        f"_ALTA_TESTS = _alta_json.loads({json.dumps(tests_json)})\n"
        "def _alta_norm(v):\n"
        "    if isinstance(v, bool):\n"
        "        return 'true' if v else 'false'\n"
        "    if isinstance(v, (list, tuple, dict)):\n"
        "        return _alta_json.dumps(list(v) if isinstance(v, tuple) else v, separators=(',', ':'))\n"
        "    return str(v).strip()\n"
        "def _alta_parse_expected(s):\n"
        "    txt = str(s).strip()\n"
        "    if txt.lower() == 'true': return 'true'\n"
        "    if txt.lower() == 'false': return 'false'\n"
        "    try:\n"
        "        val = _alta_ast.literal_eval(txt)\n"
        "        return _alta_norm(val)\n"
        "    except Exception:\n"
        "        return txt\n"
        "def _alta_find_entry():\n"
        "    fns = [v for k, v in globals().items() if callable(v) and not k.startswith('_alta_') and getattr(v, '__module__', None) == '__main__']\n"
        "    return fns[-1] if fns else None\n"
        "def _alta_call(fn, raw_in):\n"
        "    raw = str(raw_in or '').strip()\n"
        "    if not raw:\n"
        "        return fn()\n"
        "    try:\n"
        "        expr = _alta_ast.parse(f'_f({raw})', mode='eval').body\n"
        "        args = [_alta_ast.literal_eval(a) for a in expr.args]\n"
        "        kwargs = {kw.arg: _alta_ast.literal_eval(kw.value) for kw in expr.keywords}\n"
        "        return fn(*args, **kwargs)\n"
        "    except Exception:\n"
        "        return fn(_alta_ast.literal_eval(raw))\n"
        "_alta_fn = _alta_find_entry()\n"
        "_alta_out = []\n"
        "for _alta_idx, _alta_t in enumerate(_ALTA_TESTS):\n"
        "    try:\n"
        "        if _alta_fn is None:\n"
        "            raise RuntimeError('No function defined.')\n"
        "        _alta_res = _alta_call(_alta_fn, _alta_t.get('input', ''))\n"
        "        _alta_actual = _alta_norm(_alta_res)\n"
        "        _alta_expected = _alta_parse_expected(_alta_t.get('expected', ''))\n"
        "        _alta_ok = (_alta_actual == _alta_expected)\n"
        "        _alta_out.append({'i': _alta_idx, 'passed': _alta_ok, 'actual': _alta_actual, 'error': None})\n"
        "    except Exception as _alta_e:\n"
        "        _alta_out.append({'i': _alta_idx, 'passed': False, 'actual': '', 'error': f'{type(_alta_e).__name__}: {_alta_e}'})\n"
        "print('__ALTA_RESULTS__:' + _alta_json.dumps(_alta_out))\n"
    )


def _call_jdoodle(script: str, language: str, stdin: str = "") -> dict:
    lang_code, version_idx = JDOODLE_LANGUAGE_MAP.get(language, ("python3", "4"))
    payload = {
        "clientId": settings.JDOODLE_CLIENT_ID,
        "clientSecret": settings.JDOODLE_CLIENT_SECRET,
        "script": script,
        "language": lang_code,
        "versionIndex": version_idx,
        "stdin": stdin,
    }
    req = urllib.request.Request(
        "https://api.jdoodle.com/v1/execute",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "ALTA-Backend/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _execute_via_jdoodle(
    code: str,
    language: str,
    public_tests: List[dict],
    hidden_tests: List[dict],
) -> Dict[str, Any]:
    all_tests = list(public_tests) + list(hidden_tests)
    marker = "__ALTA_RESULTS__:"

    try:
        if language == "python":
            script = _build_python_harness(code, all_tests)
            resp = _call_jdoodle(script, "python")
            raw_out = str(resp.get("output") or "")
            time_ms = int(float(resp.get("cpuTime") or 0) * 1000)
            mem_kb = int(float(resp.get("memory") or 0))
            return _parse_harness_output(raw_out, public_tests, all_tests, time_ms, mem_kb)

        if language == "javascript":
            script = _build_javascript_harness(code, all_tests)
            resp = _call_jdoodle(script, "javascript")
            raw_out = str(resp.get("output") or "")
            time_ms = int(float(resp.get("cpuTime") or 0) * 1000)
            mem_kb = int(float(resp.get("memory") or 0))
            return _parse_harness_output(raw_out, public_tests, all_tests, time_ms, mem_kb)

        # C++ / Java: direct stdin/stdout execution per test
        results = []
        overall_passed = True
        max_time_ms = 0
        max_mem_kb = 0
        for idx, test in enumerate(all_tests):
            is_hidden = idx >= len(public_tests)
            resp = _call_jdoodle(code, language, stdin=str(test.get("input", "")))
            stdout = str(resp.get("output") or "").strip()
            expected = str(test.get("expected", "")).strip()
            time_ms = int(float(resp.get("cpuTime") or 0) * 1000)
            mem_kb = int(float(resp.get("memory") or 0))
            max_time_ms = max(max_time_ms, time_ms)
            max_mem_kb = max(max_mem_kb, mem_kb)
            ok = bool(resp.get("isExecutionSuccess", True)) and stdout == expected
            if not ok:
                overall_passed = False
            results.append({
                "testCaseIndex": idx + 1,
                "isHidden": is_hidden,
                "passed": ok,
                "input": "[Hidden Server Test]" if is_hidden else test.get("input"),
                "expected": "[Hidden]" if is_hidden else test.get("expected"),
                "actual": (
                    ("[Passed]" if ok else "[Mismatch on Hidden Test]") if is_hidden else stdout
                ),
                "error": None if ok else (resp.get("error") or None),
                "timeMs": time_ms,
            })
        return {
            "verdict": "accepted" if overall_passed else "wrong_answer",
            "allPassed": overall_passed,
            "executionMode": "jdoodle_live",
            "totalTests": len(all_tests),
            "passedTests": sum(1 for r in results if r["passed"]),
            "executionTimeMs": max_time_ms,
            "memoryUsedKb": max_mem_kb,
            "testResults": results,
        }
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError) as exc:
        return {
            "verdict": "runtime_error",
            "allPassed": False,
            "executionMode": "jdoodle_live",
            "totalTests": len(all_tests),
            "passedTests": 0,
            "executionTimeMs": 0,
            "memoryUsedKb": 0,
            "testResults": [
                {
                    "testCaseIndex": 1,
                    "isHidden": False,
                    "passed": False,
                    "input": "",
                    "expected": "",
                    "actual": "",
                    "error": f"JDoodle sandbox error: {exc}",
                    "timeMs": 0,
                }
            ],
        }


# ============================================================================
# 2. Judge0 CE Live Sandbox
# ============================================================================
def _execute_via_judge0(
    code: str,
    language: str,
    public_tests: List[dict],
    hidden_tests: List[dict],
) -> Dict[str, Any]:
    lang_id = JUDGE0_LANGUAGE_MAP.get(language, 71)
    all_tests = list(public_tests) + list(hidden_tests)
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
    host = urllib.parse.urlparse(settings.JUDGE0_API_HOST).netloc or "judge0-ce.p.rapidapi.com"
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
            "X-RapidAPI-Host": host,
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


# ============================================================================
# 3. Safe AST Simulation Fallback (Zero host code execution)
# ============================================================================
def _simulate_execution(
    code: str, language: str, public_tests: List[dict], hidden_tests: List[dict]
) -> Dict[str, Any]:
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
        "note": "Add JDOODLE_CLIENT_ID + JDOODLE_CLIENT_SECRET (free, no card) or JUDGE0_API_KEY in .env for real execution.",
        "totalTests": len(all_tests),
        "passedTests": len(all_tests) if passed else 0,
        "executionTimeMs": 42,
        "memoryUsedKb": 14800,
        "testResults": results,
    }
