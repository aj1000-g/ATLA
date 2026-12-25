"""
ALTA Backend - Code Execution & Original Problem Scoring Route
- Practice Round questions: all 4 must pass public + hidden tests to unlock original problem.
- Original problem: 403 unless all 4 current-round questions passed.
  Scored 40 (approach) + 30 (logic & edge cases) + 30 (tests proportional) = 100.
  - Score < 60%: re-lock problem, increment failed_rounds_count, unlock walkthrough at >=3,
                 and generate 4 NEW non-repeated practice questions.
  - Score >= 60%: unlock reference solution + award idempotent XP/tokens once.
"""

import json
from fastapi import APIRouter, Depends, HTTPException, status

from database import db_session, new_id, utc_now_iso
from models import CodeExecuteRequest
from routes.auth import require_user
from services.gemini_service import GeminiServiceError
from services.judge0_service import execute_submission
from services.scoring_service import (
    compute_original_score,
    create_next_practice_round,
    get_or_create_problem_state,
)
from services.security_service import award_tokens_for_solve, verify_problem_unlock
import supabase_store

router = APIRouter(prefix="/api/code", tags=["Code Execution"])


@router.post("/execute")
def execute_code(payload: CodeExecuteRequest, current: dict = Depends(require_user)):
    with db_session() as conn:
        if payload.isOriginalProblem:
            if not payload.problemId:
                raise HTTPException(status_code=400, detail="problemId is required for original problem submission.")
            prob_row = conn.execute(
                "SELECT * FROM coding_problems WHERE (id = ? OR slug = ?) AND is_active = 1",
                (payload.problemId, payload.problemId),
            ).fetchone()
            if not prob_row:
                raise HTTPException(status_code=404, detail="Problem not found.")
            problem = dict(prob_row)

            # STRICT SERVER LOCK: Original problem cannot be submitted before all 4 questions pass
            unlock_check = verify_problem_unlock(conn, current["sub"], payload.sessionId, problem["id"])
            if not unlock_check["unlocked"]:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=unlock_check["reason"])

            public_tests = json.loads(problem["public_test_cases"])
            hidden_tests = json.loads(problem["hidden_test_cases"])
            test_result = execute_submission(payload.code, payload.language, public_tests, hidden_tests)

            # Fail-closed Gemini checkpoint evaluation (nothing unlocks on error/invalid JSON)
            try:
                score = compute_original_score(
                    conn=conn,
                    problem=problem,
                    language=payload.language,
                    user_code=payload.code,
                    tests_passed=test_result["passedTests"],
                    tests_total=test_result["totalTests"],
                )
            except GeminiServiceError as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"Scoring service failed; nothing was unlocked. Please retry. ({exc})",
                )
            except RuntimeError as exc:
                raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))

            now = utc_now_iso()
            submission_id = new_id()
            conn.execute(
                """
                INSERT INTO code_submissions
                (id, user_id, session_id, task_id, problem_id, code, language, verdict,
                 execution_time_ms, memory_used_kb, hints_used_count, execution_mode, created_at)
                VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    submission_id,
                    current["sub"],
                    payload.sessionId,
                    problem["id"],
                    payload.code,
                    payload.language,
                    test_result["verdict"],
                    test_result["executionTimeMs"],
                    test_result["memoryUsedKb"],
                    payload.hintsUsedCount,
                    test_result["executionMode"],
                    now,
                ),
            )

            state = get_or_create_problem_state(conn, current["sub"], problem["id"], payload.sessionId)
            round_num = int(state["current_round_number"] or 1)
            session_id = payload.sessionId or state["session_id"]

            conn.execute(
                """
                INSERT INTO problem_attempts
                (id, user_id, problem_id, session_id, round_number, submission_id, code, language,
                 approach_score, logic_score, tests_score, total_score, tests_passed, tests_total,
                 checkpoint_results, detected_weak_points, passed_threshold, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    new_id(),
                    current["sub"],
                    problem["id"],
                    session_id,
                    round_num,
                    submission_id,
                    payload.code,
                    payload.language,
                    score["approachScore"],
                    score["logicScore"],
                    score["testsScore"],
                    score["totalScore"],
                    score["testsPassed"],
                    score["testsTotal"],
                    json.dumps(score["checkpoints"]),
                    json.dumps(score["weakPoints"]),
                    1 if score["passedThreshold"] else 0,
                    now,
                ),
            )

            best_score = max(int(state["best_score"]), int(score["totalScore"]))
            response = {
                **test_result,
                "submissionId": submission_id,
                "score": score,
                "solutionUnlocked": bool(state["is_solution_unlocked"] or score["passedThreshold"]),
            }

            if score["passedThreshold"]:
                conn.execute(
                    """
                    UPDATE user_problem_states
                    SET is_solution_unlocked = 1, best_score = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (best_score, now, state["id"]),
                )
                rewards = award_tokens_for_solve(conn, current["sub"], problem["id"], hints_used=payload.hintsUsedCount)
                response["rewards"] = rewards
                response["solutionUnlocked"] = True
                response["problemUnlocked"] = True
                response["walkthroughAvailable"] = bool(state["walkthrough_available"])
            else:
                failed_count = int(state["failed_rounds_count"]) + 1
                walkthrough_ready = failed_count >= 3
                conn.execute(
                    """
                    UPDATE user_problem_states
                    SET failed_rounds_count = ?, is_problem_unlocked = 0,
                        walkthrough_available = ?, weak_points = ?, best_score = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        failed_count,
                        1 if walkthrough_ready else 0,
                        json.dumps(score["weakPoints"]),
                        best_score,
                        now,
                        state["id"],
                    ),
                )
                response["solutionUnlocked"] = bool(state["is_solution_unlocked"])
                response["problemUnlocked"] = False
                response["failedRoundsCount"] = failed_count
                response["walkthroughAvailable"] = walkthrough_ready

                # Attempt to generate 4 NEW non-repeated practice questions right away
                if session_id:
                    try:
                        next_round = create_next_practice_round(
                            conn=conn,
                            user_id=current["sub"],
                            problem=problem,
                            session_id=session_id,
                            weak_points=score["weakPoints"],
                            language=payload.language,
                        )
                        response["nextRound"] = next_round
                    except GeminiServiceError as exc:
                        response["retryRoundRequired"] = True
                        response["nextRoundError"] = str(exc)

            supabase_store.sync_user_cloud_state(conn, current["sub"])
            return response

        # --- PRACTICE ROUND QUESTION EXECUTION ---
        if not payload.taskId:
            raise HTTPException(status_code=400, detail="taskId is required for practice round submission.")

        task_row = conn.execute(
            """
            SELECT g.*, r.problem_id, r.user_id AS owner_id
            FROM generated_coding_tasks g
            LEFT JOIN practice_rounds r ON r.id = g.round_id
            WHERE g.id = ?
            """,
            (payload.taskId,),
        ).fetchone()
        if not task_row or task_row["owner_id"] != current["sub"]:
            raise HTTPException(status_code=404, detail="Practice question not found.")

        public_tests = json.loads(task_row["public_test_cases"])
        hidden_tests = json.loads(task_row["hidden_test_cases"])
        result = execute_submission(payload.code, payload.language, public_tests, hidden_tests)

        now = utc_now_iso()
        submission_id = new_id()
        conn.execute(
            """
            INSERT INTO code_submissions
            (id, user_id, session_id, task_id, problem_id, code, language, verdict,
             execution_time_ms, memory_used_kb, hints_used_count, execution_mode, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                submission_id,
                current["sub"],
                payload.sessionId or task_row["session_id"],
                payload.taskId,
                task_row["problem_id"],
                payload.code,
                payload.language,
                result["verdict"],
                result["executionTimeMs"],
                result["memoryUsedKb"],
                payload.hintsUsedCount,
                result["executionMode"],
                now,
            ),
        )

        if result["allPassed"]:
            conn.execute(
                """
                UPDATE learning_progress
                SET status = 'completed', attempts_count = attempts_count + 1, completed_at = ?
                WHERE user_id = ? AND task_id = ?
                """,
                (now, current["sub"], payload.taskId),
            )
            conn.execute(
                "UPDATE challenge_90_enrollments SET tasks_completed_count = tasks_completed_count + 1 WHERE user_id = ?",
                (current["sub"],),
            )
        else:
            conn.execute(
                "UPDATE learning_progress SET attempts_count = attempts_count + 1 WHERE user_id = ? AND task_id = ?",
                (current["sub"], payload.taskId),
            )

        unlock_status = verify_problem_unlock(
            conn, current["sub"], payload.sessionId or task_row["session_id"], task_row["problem_id"]
        )
        result["submissionId"] = submission_id
        result["unlockStatus"] = unlock_status
        supabase_store.sync_user_cloud_state(conn, current["sub"])
        return result
