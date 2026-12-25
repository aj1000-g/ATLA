"""
ALTA Backend - Scoring & Practice-Round Orchestration Service
- Fixed server-side checkpoints (Approach = 40, Logic & Edge Cases = 30)
- Proportional Test Score (Tests Passed / Total = 30)
- Total computed strictly by the server (Gemini only marks checkpoints met/not met)
- Solution unlock threshold: >= 60%
- Practice Round management: 4 unique non-repeated questions per round
"""

import json
import sqlite3
from typing import Dict, List, Optional

from database import new_id, utc_now_iso
from services.gemini_service import evaluate_checkpoints, generate_practice_round

PASS_THRESHOLD = 60
ROUND_QUESTION_COUNT = 4


def get_or_create_problem_state(
    conn: sqlite3.Connection, user_id: str, problem_id: str, session_id: Optional[str] = None
) -> dict:
    row = conn.execute(
        "SELECT * FROM user_problem_states WHERE user_id = ? AND problem_id = ?",
        (user_id, problem_id),
    ).fetchone()
    if row:
        if session_id and not row["session_id"]:
            conn.execute(
                "UPDATE user_problem_states SET session_id = ?, updated_at = ? WHERE id = ?",
                (session_id, utc_now_iso(), row["id"]),
            )
            row = conn.execute("SELECT * FROM user_problem_states WHERE id = ?", (row["id"],)).fetchone()
        return dict(row)

    state_id = new_id()
    now = utc_now_iso()
    conn.execute(
        """
        INSERT INTO user_problem_states
        (id, user_id, problem_id, session_id, chat_summary, weak_points,
         current_round_number, failed_rounds_count, is_problem_unlocked,
         is_solution_unlocked, walkthrough_available, best_score, updated_at)
        VALUES (?, ?, ?, ?, '', '[]', 0, 0, 0, 0, 0, 0, ?)
        """,
        (state_id, user_id, problem_id, session_id, now),
    )
    return dict(conn.execute("SELECT * FROM user_problem_states WHERE id = ?", (state_id,)).fetchone())


def get_full_problem_state(conn: sqlite3.Connection, user_id: str, problem_id: str) -> dict:
    """Returns persisted state, rounds, attempts, and unlock flags (NO hidden tests or solutions)."""
    state = get_or_create_problem_state(conn, user_id, problem_id)

    round_rows = conn.execute(
        """
        SELECT * FROM practice_rounds
        WHERE user_id = ? AND problem_id = ?
        ORDER BY round_number ASC
        """,
        (user_id, problem_id),
    ).fetchall()

    rounds = []
    for r in round_rows:
        tasks = conn.execute(
            """
            SELECT g.id, g.title, g.concept_signature, g.target_skill, g.difficulty,
                   g.task_description, g.starter_code, g.public_test_cases, g.order_index,
                   COALESCE(lp.status, 'pending') AS status
            FROM generated_coding_tasks g
            LEFT JOIN learning_progress lp ON lp.task_id = g.id AND lp.user_id = ?
            WHERE g.round_id = ?
            ORDER BY g.order_index ASC
            """,
            (user_id, r["id"]),
        ).fetchall()
        passed_count = sum(1 for t in tasks if t["status"] == "completed")
        rounds.append({
            "roundId": r["id"],
            "roundNumber": r["round_number"],
            "status": r["status"],
            "sourceWeakPoints": json.loads(r["source_weak_points"] or "[]"),
            "passedCount": passed_count,
            "totalCount": len(tasks),
            "createdAt": r["created_at"],
            "passedAt": r["passed_at"],
            "questions": [
                {
                    "id": t["id"],
                    "title": t["title"],
                    "conceptSignature": t["concept_signature"],
                    "skill": t["target_skill"],
                    "difficulty": t["difficulty"],
                    "description": t["task_description"],
                    "starterCode": t["starter_code"],
                    "publicTestCases": json.loads(t["public_test_cases"]),
                    "status": t["status"],
                }
                for t in tasks
            ],
        })

    attempt_rows = conn.execute(
        """
        SELECT id, round_number, language, approach_score, logic_score, tests_score,
               total_score, tests_passed, tests_total, checkpoint_results,
               detected_weak_points, passed_threshold, created_at
        FROM problem_attempts
        WHERE user_id = ? AND problem_id = ?
        ORDER BY created_at DESC
        """,
        (user_id, problem_id),
    ).fetchall()

    attempts = [
        {
            "id": a["id"],
            "roundNumber": a["round_number"],
            "language": a["language"],
            "approachScore": a["approach_score"],
            "logicScore": a["logic_score"],
            "testsScore": a["tests_score"],
            "totalScore": a["total_score"],
            "testsPassed": a["tests_passed"],
            "testsTotal": a["tests_total"],
            "checkpoints": json.loads(a["checkpoint_results"] or "[]"),
            "weakPoints": json.loads(a["detected_weak_points"] or "[]"),
            "passedThreshold": bool(a["passed_threshold"]),
            "createdAt": a["created_at"],
        }
        for a in attempt_rows
    ]

    return {
        "problemId": problem_id,
        "sessionId": state["session_id"],
        "chatSummary": state["chat_summary"],
        "weakPoints": json.loads(state["weak_points"] or "[]"),
        "currentRoundNumber": int(state["current_round_number"]),
        "failedRoundsCount": int(state["failed_rounds_count"]),
        "isProblemUnlocked": bool(state["is_problem_unlocked"]),
        "isSolutionUnlocked": bool(state["is_solution_unlocked"]),
        "walkthroughAvailable": bool(state["walkthrough_available"]),
        "bestScore": int(state["best_score"]),
        "rounds": rounds,
        "attempts": attempts,
    }


def get_prior_question_history(conn: sqlite3.Connection, user_id: str, problem_id: str) -> tuple:
    """Returns (previous_titles, previous_signatures) across all prior rounds."""
    rows = conn.execute(
        """
        SELECT g.title, g.concept_signature
        FROM generated_coding_tasks g
        JOIN practice_rounds r ON r.id = g.round_id
        WHERE r.user_id = ? AND r.problem_id = ?
        """,
        (user_id, problem_id),
    ).fetchall()
    return [r["title"] for r in rows], [r["concept_signature"] for r in rows]


def create_next_practice_round(
    conn: sqlite3.Connection,
    user_id: str,
    problem: dict,
    session_id: str,
    weak_points: List[str],
    language: str = "python",
) -> dict:
    """
    Calls Gemini to generate 4 NEW non-repeated questions.
    Only persists the round AFTER Gemini returns 4 valid unique questions (fail-closed!).
    """
    prev_titles, prev_sigs = get_prior_question_history(conn, user_id, problem["id"])
    max_row = conn.execute(
        "SELECT COALESCE(MAX(round_number), 0) AS m FROM practice_rounds WHERE user_id = ? AND problem_id = ?",
        (user_id, problem["id"]),
    ).fetchone()
    next_round_num = int(max_row["m"] or 0) + 1

    # Fail-closed: if Gemini raises GeminiServiceError, DB is untouched
    questions = generate_practice_round(
        problem_title=problem["title"],
        problem_description=problem["description"],
        weak_points=weak_points,
        language=language,
        previous_titles=prev_titles,
        previous_signatures=prev_sigs,
        round_number=next_round_num,
    )

    now = utc_now_iso()
    # Mark any prior active round as superseded
    conn.execute(
        """
        UPDATE practice_rounds SET status = 'superseded'
        WHERE user_id = ? AND problem_id = ? AND status = 'active'
        """,
        (user_id, problem["id"]),
    )

    round_id = new_id()
    conn.execute(
        """
        INSERT INTO practice_rounds
        (id, user_id, problem_id, session_id, round_number, source_weak_points, status, created_at)
        VALUES (?, ?, ?, ?, ?, ?, 'active', ?)
        """,
        (round_id, user_id, problem["id"], session_id, next_round_num, json.dumps(weak_points), now),
    )

    stored_public = []
    for idx, q in enumerate(questions, start=1):
        task_id = new_id()
        conn.execute(
            """
            INSERT INTO generated_coding_tasks
            (id, session_id, round_id, title, concept_signature, target_skill, difficulty,
             task_description, starter_code, public_test_cases, hidden_test_cases,
             is_mandatory, validation_status, order_index, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 'verified', ?, ?)
            """,
            (
                task_id,
                session_id,
                round_id,
                q["title"],
                q["conceptSignature"],
                q["targetSkill"],
                q["difficulty"],
                q["description"],
                q["starterCode"],
                json.dumps(q["publicTestCases"]),
                json.dumps(q["hiddenTestCases"]),
                idx,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO learning_progress (id, user_id, session_id, task_id, status)
            VALUES (?, ?, ?, ?, 'pending')
            """,
            (new_id(), user_id, session_id, task_id),
        )
        # Never return hiddenTestCases to clients
        stored_public.append({
            "id": task_id,
            "title": q["title"],
            "conceptSignature": q["conceptSignature"],
            "skill": q["targetSkill"],
            "difficulty": q["difficulty"],
            "description": q["description"],
            "starterCode": q["starterCode"],
            "publicTestCases": q["publicTestCases"],
            "status": "pending",
        })

    # Re-lock original problem until all 4 questions in this round are passed
    state = get_or_create_problem_state(conn, user_id, problem["id"], session_id)
    conn.execute(
        """
        UPDATE user_problem_states
        SET session_id = ?, current_round_number = ?, is_problem_unlocked = 0,
            weak_points = ?, updated_at = ?
        WHERE id = ?
        """,
        (session_id, next_round_num, json.dumps(weak_points), now, state["id"]),
    )
    conn.execute(
        "UPDATE learning_sessions SET is_problem_unlocked = 0 WHERE id = ? AND user_id = ?",
        (session_id, user_id),
    )

    return {
        "roundId": round_id,
        "roundNumber": next_round_num,
        "status": "active",
        "sourceWeakPoints": weak_points,
        "passedCount": 0,
        "totalCount": ROUND_QUESTION_COUNT,
        "questions": stored_public,
    }


def compute_original_score(
    conn: sqlite3.Connection,
    problem: dict,
    language: str,
    user_code: str,
    tests_passed: int,
    tests_total: int,
) -> dict:
    """
    Loads fixed server-side checkpoints, calls Gemini to mark each met/not met,
    and deterministically computes the 40 / 30 / 30 total score on the server.
    """
    spec = conn.execute(
        "SELECT * FROM problem_scoring_specs WHERE problem_id = ?",
        (problem["id"],),
    ).fetchone()
    if not spec:
        raise RuntimeError(f"Scoring checkpoints not configured for problem '{problem['id']}'.")

    approach_cps = json.loads(spec["approach_checkpoints"])
    logic_cps = json.loads(spec["logic_checkpoints"])

    # Fail-closed: raises GeminiServiceError on failure or incomplete JSON
    eval_result = evaluate_checkpoints(
        problem_title=problem["title"],
        problem_description=problem["description"],
        language=language,
        user_code=user_code,
        approach_checkpoints=approach_cps,
        logic_checkpoints=logic_cps,
    )
    cp_map: Dict[str, dict] = eval_result["checkpoints"]

    app_total_w = sum(cp["weight"] for cp in approach_cps) or 1
    app_met_w = sum(cp["weight"] for cp in approach_cps if cp_map[cp["id"]]["met"])
    approach_score = round(40 * app_met_w / app_total_w)

    log_total_w = sum(cp["weight"] for cp in logic_cps) or 1
    log_met_w = sum(cp["weight"] for cp in logic_cps if cp_map[cp["id"]]["met"])
    logic_score = round(30 * log_met_w / log_total_w)

    tests_score = round(30 * tests_passed / tests_total) if tests_total > 0 else 0
    total_score = approach_score + logic_score + tests_score

    checkpoint_results = []
    for category, cps in (("approach", approach_cps), ("logic", logic_cps)):
        for cp in cps:
            r = cp_map[cp["id"]]
            checkpoint_results.append({
                "id": cp["id"],
                "category": category,
                "label": cp["label"],
                "weight": cp["weight"],
                "met": r["met"],
                "reason": r["reason"],
            })

    weak_points = eval_result["weakPoints"]
    if not weak_points and total_score < PASS_THRESHOLD:
        weak_points = [cp["label"] for cp in checkpoint_results if not cp["met"]][:3]

    return {
        "approachScore": approach_score,
        "logicScore": logic_score,
        "testsScore": tests_score,
        "totalScore": total_score,
        "testsPassed": tests_passed,
        "testsTotal": tests_total,
        "passedThreshold": total_score >= PASS_THRESHOLD,
        "checkpoints": checkpoint_results,
        "weakPoints": weak_points,
    }
