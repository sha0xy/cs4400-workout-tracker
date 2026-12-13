"""
Flask backend for the CS 4400 Phase IV Workout Tracker.

Run from the repo root:
    pip install -r backend/requirements.txt
    python backend/app.py
"""

import os

from flask import Flask, jsonify, request
from flask_cors import CORS

import db
import pymysql

app = Flask(__name__)

# Let the React dev server (Vite, port 5173) call /api routes
CORS(app, resources={r"/api/*": {"origins": ["http://localhost:5173", "http://127.0.0.1:5173"]}})

db.init_app(app)


# ------------------------------------------------------------
# Health check: proves both databases are reachable
# ------------------------------------------------------------
@app.get("/api/health")
def health():
    result = {"status": "ok", "mysql": None, "mongodb": None}
    status_code = 200

    try:
        with db.get_mysql().cursor() as cur:
            cur.execute(
                "SELECT "
                "(SELECT COUNT(*) FROM users)     AS users, "
                "(SELECT COUNT(*) FROM exercises) AS exercises, "
                "(SELECT COUNT(*) FROM sessions)  AS sessions, "
                "(SELECT COUNT(*) FROM sets)      AS sets"
            )
            result["mysql"] = cur.fetchone()
    except Exception as e:
        result["status"] = "error"
        result["mysql"] = {"error": str(e)}
        status_code = 500

    try:
        mongo = db.get_mongo()
        result["mongodb"] = {
            "body_metrics": mongo.body_metrics.count_documents({}),
            "workout_notes": mongo.workout_notes.count_documents({}),
        }
    except Exception as e:
        result["status"] = "error"
        result["mongodb"] = {"error": str(e)}
        status_code = 500

    return jsonify(result), status_code


# ------------------------------------------------------------
# Users: list every user for the user picker (MySQL)
# Returns a list sorted by name. Heights are sent as numbers.
# ------------------------------------------------------------
@app.get("/api/users")
def list_users():
    try:
        with db.get_mysql().cursor() as cur:
            cur.execute(
                "SELECT user_id, name, height_cm, unit_system "
                "FROM users ORDER BY name"
            )
            rows = cur.fetchall()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    for row in rows:
        if row["height_cm"] is not None:
            row["height_cm"] = float(row["height_cm"])

    return jsonify(rows)


VALID_CATEGORIES = {"machine", "free_weight", "bodyweight"}

# ------------------------------------------------------------
# Exercises: search the exercise list (MySQL)
# Optional query params:
#   name      partial match, case insensitive (?name=bench)
#   category  machine, free_weight, or bodyweight
# Returns a list sorted by name. Bad category returns 400.
# ------------------------------------------------------------
@app.get("/api/exercises")
def get_exercises():
    name = (request.args.get("name") or "").strip()
    category = request.args.get("category")

    if category and category not in VALID_CATEGORIES:
        return jsonify({"error": f"category must be one of {sorted(VALID_CATEGORIES)}"}), 400

    sql = "SELECT exercise_id, name, category FROM exercises WHERE 1=1"
    params = []

    if name:
        sql += " AND name LIKE %s"
        params.append(f"%{name}%")
    if category:
        sql += " AND category = %s"
        params.append(category)

    sql += " ORDER BY name"

    try:
        with db.get_mysql().cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    return jsonify(rows)


# ------------------------------------------------------------
# Plans: list one user's plans (MySQL)
# Required query param:
#   user_id   the user picked in the user picker
# Returns each plan with how many exercises it has and when it
# was last used in a session. Sorted by plan name.
# ------------------------------------------------------------
@app.get("/api/plans")
def list_plans():
    user_id = request.args.get("user_id", type=int)
    if user_id is None:
        return jsonify({"error": "user_id is required"}), 400

    sql = """
        SELECT p.plan_id, p.name, p.created_at,
               (SELECT COUNT(*) FROM plan_exercises pe
                 WHERE pe.plan_id = p.plan_id)        AS exercise_count,
               (SELECT MAX(s.started_at) FROM sessions s
                 WHERE s.plan_id = p.plan_id)         AS last_used
        FROM plans p
        WHERE p.user_id = %s
        ORDER BY p.name
    """
    try:
        with db.get_mysql().cursor() as cur:
            cur.execute(sql, (user_id,))
            rows = cur.fetchall()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    # Send dates as ISO text (2026-12-12T18:30:00) so React can parse them
    for row in rows:
        row["created_at"] = row["created_at"].isoformat()
        row["last_used"] = row["last_used"].isoformat() if row["last_used"] else None

    return jsonify(rows)


# ------------------------------------------------------------
# Plans: one plan with its exercises in order (MySQL)
# Joins plans, plan_exercises, and exercises.
# Returns 404 if the plan does not exist.
# ------------------------------------------------------------
@app.get("/api/plans/<int:plan_id>")
def get_plan(plan_id):
    try:
        with db.get_mysql().cursor() as cur:
            cur.execute(
                "SELECT plan_id, user_id, name, created_at FROM plans WHERE plan_id = %s",
                (plan_id,),
            )
            plan = cur.fetchone()
            if plan is None:
                return jsonify({"error": "plan not found"}), 404

            cur.execute(
                """
                SELECT pe.plan_exercise_id, pe.position,
                       e.exercise_id, e.name, e.category,
                       pe.target_sets, pe.target_reps
                FROM plan_exercises pe
                JOIN exercises e ON e.exercise_id = pe.exercise_id
                WHERE pe.plan_id = %s
                ORDER BY pe.position
                """,
                (plan_id,),
            )
            plan["exercises"] = cur.fetchall()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    plan["created_at"] = plan["created_at"].isoformat()
    return jsonify(plan)


# ------------------------------------------------------------
# Plan helpers
# ------------------------------------------------------------
def validate_plan_exercises(exercises):
    """Check the exercises list sent from the frontend.
    Each item needs exercise_id, target_sets, and target_reps.
    Returns an error message, or None if the list is fine."""
    if not isinstance(exercises, list) or len(exercises) == 0:
        return "exercises must be a non empty list"
    for i, item in enumerate(exercises, start=1):
        for key in ("exercise_id", "target_sets", "target_reps"):
            value = item.get(key) if isinstance(item, dict) else None
            if not isinstance(value, int) or value <= 0:
                return f"exercise {i}: {key} must be a positive whole number"
    return None


def write_plan_exercises(cur, plan_id, exercises):
    """Replace a plan's exercises. Position follows list order (1, 2, 3...)."""
    cur.execute("DELETE FROM plan_exercises WHERE plan_id = %s", (plan_id,))
    cur.executemany(
        "INSERT INTO plan_exercises (plan_id, exercise_id, position, target_sets, target_reps) "
        "VALUES (%s, %s, %s, %s, %s)",
        [
            (plan_id, ex["exercise_id"], pos, ex["target_sets"], ex["target_reps"])
            for pos, ex in enumerate(exercises, start=1)
        ],
    )


def integrity_error_response(e):
    """Turn MySQL constraint errors into clear API errors."""
    code = e.args[0]
    if code == 1062:   # duplicate key: plan name already used by this user
        return jsonify({"error": "you already have a plan with that name"}), 409
    if code == 1452:   # foreign key: user or exercise does not exist
        return jsonify({"error": "user or exercise does not exist"}), 400
    return jsonify({"error": str(e)}), 400


# ------------------------------------------------------------
# Plans: create a plan (MySQL)
# Body: {"user_id": 1, "name": "Push",
#        "exercises": [{"exercise_id": 1, "target_sets": 4, "target_reps": 6}, ...]}
# Returns 201 with the new plan_id.
# ------------------------------------------------------------
@app.post("/api/plans")
def create_plan():
    body = request.get_json(silent=True) or {}
    user_id = body.get("user_id")
    name = (body.get("name") or "").strip()
    exercises = body.get("exercises")

    if not isinstance(user_id, int):
        return jsonify({"error": "user_id is required"}), 400
    if not name:
        return jsonify({"error": "name is required"}), 400
    error = validate_plan_exercises(exercises)
    if error:
        return jsonify({"error": error}), 400

    conn = db.get_mysql()
    try:
        with conn.cursor() as cur:
            cur.execute("INSERT INTO plans (user_id, name) VALUES (%s, %s)", (user_id, name))
            plan_id = cur.lastrowid
            write_plan_exercises(cur, plan_id, exercises)
        conn.commit()
    except pymysql.err.IntegrityError as e:
        conn.rollback()
        return integrity_error_response(e)
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500

    return jsonify({"plan_id": plan_id}), 201


# ------------------------------------------------------------
# Plans: update a plan's name and/or exercises (MySQL)
# Body: {"name": "New name"} and/or {"exercises": [...]}
# Sending exercises replaces the whole list.
# ------------------------------------------------------------
@app.put("/api/plans/<int:plan_id>")
def update_plan(plan_id):
    body = request.get_json(silent=True) or {}
    name = body.get("name")
    exercises = body.get("exercises")

    if name is None and exercises is None:
        return jsonify({"error": "send name and/or exercises"}), 400
    if name is not None:
        name = name.strip()
        if not name:
            return jsonify({"error": "name cannot be empty"}), 400
    if exercises is not None:
        error = validate_plan_exercises(exercises)
        if error:
            return jsonify({"error": error}), 400

    conn = db.get_mysql()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT plan_id FROM plans WHERE plan_id = %s", (plan_id,))
            if cur.fetchone() is None:
                return jsonify({"error": "plan not found"}), 404
            if name is not None:
                cur.execute("UPDATE plans SET name = %s WHERE plan_id = %s", (name, plan_id))
            if exercises is not None:
                write_plan_exercises(cur, plan_id, exercises)
        conn.commit()
    except pymysql.err.IntegrityError as e:
        conn.rollback()
        return integrity_error_response(e)
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500

    return jsonify({"plan_id": plan_id})


# ------------------------------------------------------------
# Plans: delete a plan (MySQL)
# Its plan_exercises are deleted by ON DELETE CASCADE.
# Past sessions are kept. Their plan_id becomes NULL (ON DELETE SET NULL).
# ------------------------------------------------------------
@app.delete("/api/plans/<int:plan_id>")
def delete_plan(plan_id):
    conn = db.get_mysql()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM plans WHERE plan_id = %s", (plan_id,))
            deleted = cur.rowcount
        conn.commit()
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500

    if deleted == 0:
        return jsonify({"error": "plan not found"}), 404
    return jsonify({"deleted": plan_id})


# ------------------------------------------------------------
# Sessions: save a session as a plan (MySQL)
# Builds the plan from the session's sets:
#   exercise order = order they were first done
#   target_sets    = number of sets done
#   target_reps    = average reps, rounded
# Body: {"name": "My plan"}  creates a new plan
#   or  {"plan_id": 3}       replaces that plan's exercises
#                            (used for "update the plan?" after a session)
# ------------------------------------------------------------
@app.post("/api/sessions/<int:session_id>/save-as-plan")
def save_session_as_plan(session_id):
    body = request.get_json(silent=True) or {}
    name = (body.get("name") or "").strip()
    target_plan_id = body.get("plan_id")

    if not name and not isinstance(target_plan_id, int):
        return jsonify({"error": "send a name for a new plan, or a plan_id to update"}), 400

    conn = db.get_mysql()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT user_id FROM sessions WHERE session_id = %s", (session_id,))
            session = cur.fetchone()
            if session is None:
                return jsonify({"error": "session not found"}), 404

            cur.execute(
                """
                SELECT exercise_id,
                       COUNT(*)          AS target_sets,
                       ROUND(AVG(reps))  AS target_reps
                FROM sets
                WHERE session_id = %s
                GROUP BY exercise_id
                ORDER BY MIN(set_id)
                """,
                (session_id,),
            )
            exercises = [
                {"exercise_id": r["exercise_id"],
                 "target_sets": int(r["target_sets"]),
                 "target_reps": int(r["target_reps"])}
                for r in cur.fetchall()
            ]
            if not exercises:
                return jsonify({"error": "session has no sets to save"}), 400

            if isinstance(target_plan_id, int):
                # Update an existing plan. It must belong to the same user.
                cur.execute("SELECT user_id FROM plans WHERE plan_id = %s", (target_plan_id,))
                plan = cur.fetchone()
                if plan is None:
                    return jsonify({"error": "plan not found"}), 404
                if plan["user_id"] != session["user_id"]:
                    return jsonify({"error": "plan belongs to a different user"}), 400
                plan_id = target_plan_id
                status = 200
            else:
                cur.execute(
                    "INSERT INTO plans (user_id, name) VALUES (%s, %s)",
                    (session["user_id"], name),
                )
                plan_id = cur.lastrowid
                status = 201

            write_plan_exercises(cur, plan_id, exercises)
        conn.commit()
    except pymysql.err.IntegrityError as e:
        conn.rollback()
        return integrity_error_response(e)
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500

    return jsonify({"plan_id": plan_id, "exercises": exercises}), status


if __name__ == "__main__":
    port = int(os.getenv("FLASK_PORT", "5001"))
    app.run(host="127.0.0.1", port=port, debug=True)
