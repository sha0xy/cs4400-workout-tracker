"""
Flask backend for the CS 4400 Phase IV Workout Tracker.

Run from the repo root:
    pip install -r backend/requirements.txt
    python backend/app.py
"""

import os

from flask import Flask, jsonify, request
from flask_cors import CORS
from datetime import date, datetime, timedelta
from bisect import bisect_right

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


# ------------------------------------------------------------
# Sessions: one user's workout history (MySQL)
# Required query param:
#   user_id
# Optional query params (YYYY-MM-DD, both days included):
#   start, end
# Uses the session_volume view for set counts and volume, and
# joins plans for the plan name. Newest first.
# ------------------------------------------------------------
@app.get("/api/sessions")
def list_sessions():
    user_id = request.args.get("user_id", type=int)
    if user_id is None:
        return jsonify({"error": "user_id is required"}), 400

    try:
        start = date.fromisoformat(request.args["start"]) if request.args.get("start") else None
        end = date.fromisoformat(request.args["end"]) if request.args.get("end") else None
    except ValueError:
        return jsonify({"error": "start and end must be YYYY-MM-DD"}), 400

    sql = """
        SELECT v.*, s.plan_id, p.name AS plan_name
        FROM session_volume v
        JOIN sessions s    ON s.session_id = v.session_id
        LEFT JOIN plans p  ON p.plan_id = s.plan_id
        WHERE v.user_id = %s
    """
    params = [user_id]

    if start:
        sql += " AND v.started_at >= %s"
        params.append(start)
    if end:
        # Include the whole end day
        sql += " AND v.started_at < %s"
        params.append(end + timedelta(days=1))

    sql += " ORDER BY v.started_at DESC"

    try:
        with db.get_mysql().cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        add_bodyweight_volume(user_id, rows)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    # Convert dates to plain JSON values
    for row in rows:
        row["started_at"] = row["started_at"].isoformat()
        row["session_date"] = row["session_date"].isoformat()

    return jsonify(rows)


# ------------------------------------------------------------
# Sessions: auto close forgotten sessions
# A session still running 24 hours after it started was almost
# surely forgotten. Close it with a fixed 2 hour duration so it
# counts in history and summaries, and does not block a new start.
# The sets table has no timestamps, so "inactive" is measured
# from started_at.
# ------------------------------------------------------------
STALE_SESSION_HOURS = 24
AUTO_CLOSE_DURATION_SEC = 2 * 60 * 60


def close_stale_sessions(cur, user_id):
    """Close this user's forgotten sessions. Returns how many were closed."""
    cur.execute(
        "UPDATE sessions SET duration_sec = %s "
        "WHERE user_id = %s AND duration_sec IS NULL "
        "AND started_at < NOW() - INTERVAL %s HOUR",
        (AUTO_CLOSE_DURATION_SEC, user_id, STALE_SESSION_HOURS),
    )
    return cur.rowcount


# ------------------------------------------------------------
# Sessions: the user's running session, if any (MySQL)
# Required query param:
#   user_id
# First auto closes forgotten sessions (see above), then returns
# the running session, or null if there is none.
# Used by the Log Session page to resume after a refresh.
# Note: this GET can change data, but running it twice gives the
# same result, so it is safe to call on every page load.
# ------------------------------------------------------------
@app.get("/api/sessions/running")
def running_session():
    user_id = request.args.get("user_id", type=int)
    if user_id is None:
        return jsonify({"error": "user_id is required"}), 400

    conn = db.get_mysql()
    try:
        with conn.cursor() as cur:
            auto_closed = close_stale_sessions(cur, user_id)
            cur.execute(
                "SELECT session_id, plan_id, started_at FROM sessions "
                "WHERE user_id = %s AND duration_sec IS NULL "
                "ORDER BY started_at DESC LIMIT 1",
                (user_id,),
            )
            row = cur.fetchone()
        conn.commit()
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500

    if row:
        row["started_at"] = row["started_at"].isoformat()
    return jsonify({"running": row, "auto_closed": auto_closed})

# ------------------------------------------------------------
# Session helpers
# ------------------------------------------------------------
def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def session_exercise_summary(cur, session_id):
    """Exercises done in a session, in the order first done, with set counts."""
    cur.execute(
        """
        SELECT exercise_id, COUNT(*) AS set_count
        FROM sets
        WHERE session_id = %s
        GROUP BY exercise_id
        ORDER BY MIN(set_id)
        """,
        (session_id,),
    )
    return [(r["exercise_id"], int(r["set_count"])) for r in cur.fetchall()]


def plan_exercise_summary(cur, plan_id):
    """Exercises in a plan, in order, with target set counts."""
    cur.execute(
        "SELECT exercise_id, target_sets FROM plan_exercises WHERE plan_id = %s ORDER BY position",
        (plan_id,),
    )
    return [(r["exercise_id"], r["target_sets"]) for r in cur.fetchall()]


# ------------------------------------------------------------
# Sessions: start a session (MySQL)
# Body: {"user_id": 1, "plan_id": 2}   plan_id is optional
# Sets started_at to now. duration_sec stays NULL until stopped.
# A user can only have one running session at a time (409).
# ------------------------------------------------------------
@app.post("/api/sessions")
def start_session():
    body = request.get_json(silent=True) or {}
    user_id = body.get("user_id")
    plan_id = body.get("plan_id")

    if not isinstance(user_id, int):
        return jsonify({"error": "user_id is required"}), 400
    if plan_id is not None and not isinstance(plan_id, int):
        return jsonify({"error": "plan_id must be a number"}), 400

    conn = db.get_mysql()
    try:
        with conn.cursor() as cur:
            # A forgotten session should not block a new one
            close_stale_sessions(cur, user_id)
            cur.execute(
                "SELECT session_id FROM sessions WHERE user_id = %s AND duration_sec IS NULL",
                (user_id,),
            )
            running = cur.fetchone()
            if running:
                return jsonify({"error": "a session is already running",
                                "session_id": running["session_id"]}), 409

            if plan_id is not None:
                cur.execute("SELECT user_id FROM plans WHERE plan_id = %s", (plan_id,))
                plan = cur.fetchone()
                if plan is None or plan["user_id"] != user_id:
                    return jsonify({"error": "plan not found for this user"}), 400

            cur.execute(
                "INSERT INTO sessions (user_id, plan_id, started_at) VALUES (%s, %s, NOW())",
                (user_id, plan_id),
            )
            session_id = cur.lastrowid
        conn.commit()
    except pymysql.err.IntegrityError as e:
        conn.rollback()
        return integrity_error_response(e)
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500

    return jsonify({"session_id": session_id}), 201


# ------------------------------------------------------------
# Sessions: stop the timer (MySQL)
# Sets duration_sec from started_at to now.
# Also reports plan_changed, so the app can ask
# "Do you want to update the plan?" It is true when the
# exercises, their order, or their set counts differ from the plan.
# ------------------------------------------------------------
@app.post("/api/sessions/<int:session_id>/stop")
def stop_session(session_id):
    conn = db.get_mysql()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT plan_id, duration_sec FROM sessions WHERE session_id = %s",
                (session_id,),
            )
            session = cur.fetchone()
            if session is None:
                return jsonify({"error": "session not found"}), 404
            if session["duration_sec"] is not None:
                return jsonify({"error": "session already stopped"}), 409

            cur.execute(
                "UPDATE sessions SET duration_sec = TIMESTAMPDIFF(SECOND, started_at, NOW()) "
                "WHERE session_id = %s",
                (session_id,),
            )
            cur.execute("SELECT duration_sec FROM sessions WHERE session_id = %s", (session_id,))
            duration_sec = cur.fetchone()["duration_sec"]

            plan_changed = False
            if session["plan_id"] is not None:
                plan_changed = (
                    session_exercise_summary(cur, session_id)
                    != plan_exercise_summary(cur, session["plan_id"])
                )
        conn.commit()
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500

    return jsonify({
        "session_id": session_id,
        "duration_sec": duration_sec,
        "plan_id": session["plan_id"],
        "plan_changed": plan_changed,
    })


# ------------------------------------------------------------
# Sessions: one session with its sets and its note
# Reads MySQL (sessions, plans, sets, exercises) and
# MongoDB (workout_notes, found by the session_unique index).
# ------------------------------------------------------------
@app.get("/api/sessions/<int:session_id>")
def get_session(session_id):
    try:
        with db.get_mysql().cursor() as cur:
            cur.execute(
                """
                SELECT s.session_id, s.user_id, s.plan_id, p.name AS plan_name,
                       s.started_at, s.duration_sec
                FROM sessions s
                LEFT JOIN plans p ON p.plan_id = s.plan_id
                WHERE s.session_id = %s
                """,
                (session_id,),
            )
            session = cur.fetchone()
            if session is None:
                return jsonify({"error": "session not found"}), 404

            cur.execute(
                """
                SELECT st.set_id, st.exercise_id, e.name AS exercise_name, e.category,
                       st.set_number, st.weight_kg, st.reps
                FROM sets st
                JOIN exercises e ON e.exercise_id = st.exercise_id
                WHERE st.session_id = %s
                ORDER BY st.set_id
                """,
                (session_id,),
            )
            sets = cur.fetchall()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    for row in sets:
        row["weight_kg"] = float(row["weight_kg"])
    session["started_at"] = session["started_at"].isoformat()
    session["sets"] = sets

    try:
        note = db.get_mongo().workout_notes.find_one({"session_id": session_id}, {"_id": 0})
        if note and isinstance(note.get("date"), datetime):
            note["date"] = note["date"].isoformat()
        session["note"] = note
    except Exception as e:
        session["note"] = None
        session["note_error"] = str(e)

    return jsonify(session)


# ------------------------------------------------------------
# Sessions: edit start time and/or duration (MySQL)
# Body: {"started_at": "2026-12-12T18:30:00", "duration_sec": 3600}
# ------------------------------------------------------------
@app.put("/api/sessions/<int:session_id>")
def update_session(session_id):
    body = request.get_json(silent=True) or {}
    updates, params = [], []

    if "started_at" in body:
        try:
            started_at = datetime.fromisoformat(body["started_at"])
        except (TypeError, ValueError):
            return jsonify({"error": "started_at must be YYYY-MM-DDTHH:MM:SS"}), 400
        if started_at > datetime.now():
            return jsonify({"error": "started_at cannot be in the future"}), 400
        updates.append("started_at = %s")
        params.append(started_at)

    if "duration_sec" in body:
        duration = body["duration_sec"]
        if not isinstance(duration, int) or isinstance(duration, bool) or duration < 0:
            return jsonify({"error": "duration_sec must be a whole number, 0 or more"}), 400
        updates.append("duration_sec = %s")
        params.append(duration)

    if not updates:
        return jsonify({"error": "send started_at and/or duration_sec"}), 400

    conn = db.get_mysql()
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE sessions SET {', '.join(updates)} WHERE session_id = %s",
                (*params, session_id),
            )
            cur.execute("SELECT session_id FROM sessions WHERE session_id = %s", (session_id,))
            if cur.fetchone() is None:
                return jsonify({"error": "session not found"}), 404
        conn.commit()
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500

    return jsonify({"session_id": session_id})


# ------------------------------------------------------------
# Sessions: delete a session (MySQL and MongoDB)
# MySQL deletes its sets by ON DELETE CASCADE.
# There are no foreign keys across databases, so the app
# deletes the session's MongoDB note itself.
# ------------------------------------------------------------
@app.delete("/api/sessions/<int:session_id>")
def delete_session(session_id):
    conn = db.get_mysql()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM sessions WHERE session_id = %s", (session_id,))
            deleted = cur.rowcount
        conn.commit()
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500

    if deleted == 0:
        return jsonify({"error": "session not found"}), 404

    result = {"deleted": session_id, "note_deleted": False}
    try:
        res = db.get_mongo().workout_notes.delete_one({"session_id": session_id})
        result["note_deleted"] = res.deleted_count == 1
    except Exception as e:
        # The session is gone. Report the leftover note instead of failing.
        result["note_error"] = str(e)

    return jsonify(result)


# ------------------------------------------------------------
# Sets: add a set to a session (MySQL)
# Body: {"exercise_id": 1, "weight_kg": 80, "reps": 6}
# set_number is the next number for that exercise in the session.
# For bodyweight exercises, weight_kg is the added weight (0 if none).
# ------------------------------------------------------------
@app.post("/api/sessions/<int:session_id>/sets")
def add_set(session_id):
    body = request.get_json(silent=True) or {}
    exercise_id = body.get("exercise_id")
    weight_kg = body.get("weight_kg", 0)
    reps = body.get("reps")

    if not isinstance(exercise_id, int):
        return jsonify({"error": "exercise_id is required"}), 400
    if not is_number(weight_kg) or weight_kg < 0:
        return jsonify({"error": "weight_kg must be 0 or more"}), 400
    if not isinstance(reps, int) or isinstance(reps, bool) or reps <= 0:
        return jsonify({"error": "reps must be a whole number above 0"}), 400

    conn = db.get_mysql()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT session_id FROM sessions WHERE session_id = %s", (session_id,))
            if cur.fetchone() is None:
                return jsonify({"error": "session not found"}), 404

            cur.execute(
                "SELECT COALESCE(MAX(set_number), 0) + 1 AS next_num "
                "FROM sets WHERE session_id = %s AND exercise_id = %s",
                (session_id, exercise_id),
            )
            set_number = cur.fetchone()["next_num"]

            cur.execute(
                "INSERT INTO sets (session_id, exercise_id, set_number, weight_kg, reps) "
                "VALUES (%s, %s, %s, %s, %s)",
                (session_id, exercise_id, set_number, round(weight_kg, 2), reps),
            )
            set_id = cur.lastrowid
        conn.commit()
    except pymysql.err.IntegrityError as e:
        conn.rollback()
        return integrity_error_response(e)
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500

    return jsonify({"set_id": set_id, "set_number": set_number}), 201


# ------------------------------------------------------------
# Sets: edit a set's weight and/or reps (MySQL)
# Body: {"weight_kg": 82.5, "reps": 5}
# ------------------------------------------------------------
@app.put("/api/sets/<int:set_id>")
def update_set(set_id):
    body = request.get_json(silent=True) or {}
    updates, params = [], []

    if "weight_kg" in body:
        if not is_number(body["weight_kg"]) or body["weight_kg"] < 0:
            return jsonify({"error": "weight_kg must be 0 or more"}), 400
        updates.append("weight_kg = %s")
        params.append(round(body["weight_kg"], 2))
    if "reps" in body:
        reps = body["reps"]
        if not isinstance(reps, int) or isinstance(reps, bool) or reps <= 0:
            return jsonify({"error": "reps must be a whole number above 0"}), 400
        updates.append("reps = %s")
        params.append(reps)

    if not updates:
        return jsonify({"error": "send weight_kg and/or reps"}), 400

    conn = db.get_mysql()
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"UPDATE sets SET {', '.join(updates)} WHERE set_id = %s",
                (*params, set_id),
            )
            cur.execute("SELECT set_id FROM sets WHERE set_id = %s", (set_id,))
            if cur.fetchone() is None:
                return jsonify({"error": "set not found"}), 404
        conn.commit()
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500

    return jsonify({"set_id": set_id})


# ------------------------------------------------------------
# Sets: delete a set (MySQL)
# Later sets of the same exercise move up one number,
# so set numbers stay 1, 2, 3 with no gaps.
# ------------------------------------------------------------
@app.delete("/api/sets/<int:set_id>")
def delete_set(set_id):
    conn = db.get_mysql()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT session_id, exercise_id, set_number FROM sets WHERE set_id = %s",
                (set_id,),
            )
            row = cur.fetchone()
            if row is None:
                return jsonify({"error": "set not found"}), 404

            cur.execute("DELETE FROM sets WHERE set_id = %s", (set_id,))
            cur.execute(
                "UPDATE sets SET set_number = set_number - 1 "
                "WHERE session_id = %s AND exercise_id = %s AND set_number > %s "
                "ORDER BY set_number",
                (row["session_id"], row["exercise_id"], row["set_number"]),
            )
        conn.commit()
    except Exception as e:
        conn.rollback()
        return jsonify({"error": str(e)}), 500

    return jsonify({"deleted": set_id})


# ------------------------------------------------------------
# Body metric helpers
# ------------------------------------------------------------
# Allowed range for each measurement. Anything outside is a typo.
METRIC_RANGES = {
    "weight_kg":    (20, 400),
    "body_fat_pct": (2, 70),
    "waist_cm":     (30, 200),
}


def parse_day(text):
    """Turn 'YYYY-MM-DD' into a datetime at midnight, which is how
    body_metrics stores dates. Returns None if the text is bad."""
    try:
        d = date.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return datetime(d.year, d.month, d.day)


def user_exists(user_id):
    """MongoDB has no foreign keys, so check the user in MySQL."""
    with db.get_mysql().cursor() as cur:
        cur.execute("SELECT 1 FROM users WHERE user_id = %s", (user_id,))
        return cur.fetchone() is not None


def metric_to_json(doc):
    doc.pop("_id", None)
    doc["date"] = doc["date"].date().isoformat()
    return doc


def body_weight_on(user_id, day):
    """Latest logged body weight on or before a day, or None.
    Uses the user_date_unique index. Used for bodyweight volume."""
    doc = db.get_mongo().body_metrics.find_one(
        {"user_id": user_id, "date": {"$lte": day}, "weight_kg": {"$exists": True}},
        sort=[("date", -1)],
    )
    return doc["weight_kg"] if doc else None


# ------------------------------------------------------------
# Metrics: one user's body metrics in a date range (MongoDB)
# Required query param:
#   user_id
# Optional query params (YYYY-MM-DD, both days included):
#   start, end
# Oldest first, for the trend chart.
# Uses the user_date_unique index (access pattern 1).
# ------------------------------------------------------------
@app.get("/api/metrics")
def list_metrics():
    user_id = request.args.get("user_id", type=int)
    if user_id is None:
        return jsonify({"error": "user_id is required"}), 400

    query = {"user_id": user_id}
    date_filter = {}
    if request.args.get("start"):
        start = parse_day(request.args["start"])
        if start is None:
            return jsonify({"error": "start must be YYYY-MM-DD"}), 400
        date_filter["$gte"] = start
    if request.args.get("end"):
        end = parse_day(request.args["end"])
        if end is None:
            return jsonify({"error": "end must be YYYY-MM-DD"}), 400
        date_filter["$lte"] = end
    if date_filter:
        query["date"] = date_filter

    try:
        docs = db.get_mongo().body_metrics.find(query).sort("date", 1)
        return jsonify([metric_to_json(d) for d in docs])
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ------------------------------------------------------------
# Metrics: latest entry on or before a day (MongoDB)
# Required query param:
#   user_id
# Optional query param:
#   date   YYYY-MM-DD, defaults to today
# ------------------------------------------------------------
@app.get("/api/metrics/latest")
def latest_metric():
    user_id = request.args.get("user_id", type=int)
    if user_id is None:
        return jsonify({"error": "user_id is required"}), 400

    day = parse_day(request.args.get("date") or date.today().isoformat())
    if day is None:
        return jsonify({"error": "date must be YYYY-MM-DD"}), 400

    try:
        doc = db.get_mongo().body_metrics.find_one(
            {"user_id": user_id, "date": {"$lte": day}}, sort=[("date", -1)]
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    if doc is None:
        return jsonify({"error": "no metrics logged yet"}), 404
    return jsonify(metric_to_json(doc))


# ------------------------------------------------------------
# Metrics: log body metrics for a day (MongoDB)
# Body: {"user_id": 1, "date": "2026-12-13",
#        "weight_kg": 80.5, "body_fat_pct": 15.2, "waist_cm": 82}
# Every measurement is optional, but send at least one.
# If the day already has an entry, the new one replaces it
# (the unique index allows one entry per user per day).
# Returns 201 for a new day, 200 for a replaced day.
# ------------------------------------------------------------
@app.post("/api/metrics")
def log_metric():
    body = request.get_json(silent=True) or {}
    user_id = body.get("user_id")
    if not isinstance(user_id, int):
        return jsonify({"error": "user_id is required"}), 400

    day = parse_day(body.get("date") or date.today().isoformat())
    if day is None:
        return jsonify({"error": "date must be YYYY-MM-DD"}), 400
    if day.date() > date.today():
        return jsonify({"error": "date cannot be in the future"}), 400

    doc = {"user_id": user_id, "date": day}
    for field, (low, high) in METRIC_RANGES.items():
        value = body.get(field)
        if value is None:
            continue
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not (low <= value <= high):
            return jsonify({"error": f"{field} must be between {low} and {high}"}), 400
        # 2 decimals, so pounds converted to kg come back as the same pounds
        doc[field] = round(float(value), 2)

    if len(doc) == 2:
        return jsonify({"error": "send at least one of " + ", ".join(METRIC_RANGES)}), 400

    try:
        if not user_exists(user_id):
            return jsonify({"error": "user does not exist"}), 400
        result = db.get_mongo().body_metrics.replace_one(
            {"user_id": user_id, "date": day}, doc, upsert=True
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    status = 201 if result.upserted_id is not None else 200
    return jsonify(metric_to_json(doc)), status


# ------------------------------------------------------------
# Metrics: delete one day's entry (MongoDB)
# Query params: user_id, date (YYYY-MM-DD)
# ------------------------------------------------------------
@app.delete("/api/metrics")
def delete_metric():
    user_id = request.args.get("user_id", type=int)
    day = parse_day(request.args.get("date"))
    if user_id is None or day is None:
        return jsonify({"error": "user_id and date (YYYY-MM-DD) are required"}), 400

    try:
        result = db.get_mongo().body_metrics.delete_one({"user_id": user_id, "date": day})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    if result.deleted_count == 0:
        return jsonify({"error": "no entry for that day"}), 404
    return jsonify({"deleted": day.date().isoformat()})


# ============================================================
# NOTES (MongoDB)
# ============================================================
NOTE_TEXT_MAX = 1000
NOTE_TAGS_MAX = 5


def note_to_json(doc):
    doc.pop("_id", None)
    doc["date"] = doc["date"].isoformat()
    return doc


# ------------------------------------------------------------
# Notes: one user's notes, newest first (MongoDB)
# Required query param:
#   user_id
# Optional query params:
#   limit   how many notes (default 20, max 100)
#   start, end   YYYY-MM-DD, both days included
# Uses the user_date_desc index (access pattern 2).
# ------------------------------------------------------------
@app.get("/api/notes")
def list_notes():
    user_id = request.args.get("user_id", type=int)
    if user_id is None:
        return jsonify({"error": "user_id is required"}), 400
    limit = min(max(request.args.get("limit", 20, type=int), 1), 100)

    query = {"user_id": user_id}
    date_filter = {}
    if request.args.get("start"):
        start = parse_day(request.args["start"])
        if start is None:
            return jsonify({"error": "start must be YYYY-MM-DD"}), 400
        date_filter["$gte"] = start
    if request.args.get("end"):
        end = parse_day(request.args["end"])
        if end is None:
            return jsonify({"error": "end must be YYYY-MM-DD"}), 400
        date_filter["$lt"] = end + timedelta(days=1)   # include the whole end day
    if date_filter:
        query["date"] = date_filter

    try:
        docs = db.get_mongo().workout_notes.find(query).sort("date", -1).limit(limit)
        return jsonify([note_to_json(d) for d in docs])
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ------------------------------------------------------------
# Notes: add or replace a session's note (MongoDB)
# Body: {"feeling": 4, "soreness": 2, "text": "Felt strong",
#        "tags": ["new pr"]}            text and tags are optional
# user_id and date are copied from the MySQL session, so the
# note always matches its session.
# Returns 201 for a new note, 200 for a replaced note.
# ------------------------------------------------------------
@app.put("/api/sessions/<int:session_id>/note")
def save_note(session_id):
    body = request.get_json(silent=True) or {}

    for field in ("feeling", "soreness"):
        value = body.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or not (1 <= value <= 5):
            return jsonify({"error": f"{field} must be a whole number from 1 to 5"}), 400

    text = (body.get("text") or "").strip()
    if len(text) > NOTE_TEXT_MAX:
        return jsonify({"error": f"text must be {NOTE_TEXT_MAX} characters or less"}), 400

    tags = body.get("tags")
    if tags is not None:
        if (not isinstance(tags, list) or len(tags) > NOTE_TAGS_MAX
                or not all(isinstance(t, str) and t.strip() for t in tags)):
            return jsonify({"error": f"tags must be a list of up to {NOTE_TAGS_MAX} words"}), 400
        tags = [t.strip().lower() for t in tags]

    try:
        with db.get_mysql().cursor() as cur:
            cur.execute(
                "SELECT user_id, started_at FROM sessions WHERE session_id = %s",
                (session_id,),
            )
            session = cur.fetchone()
        if session is None:
            return jsonify({"error": "session not found"}), 404

        doc = {
            "session_id": session_id,
            "user_id": session["user_id"],
            "date": session["started_at"],
            "feeling": body["feeling"],
            "soreness": body["soreness"],
            "text": text,
        }
        if tags:
            doc["tags"] = tags

        result = db.get_mongo().workout_notes.replace_one(
            {"session_id": session_id}, doc, upsert=True
        )
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    status = 201 if result.upserted_id is not None else 200
    return jsonify(note_to_json(doc)), status


# ------------------------------------------------------------
# Notes: delete a session's note (MongoDB)
# ------------------------------------------------------------
@app.delete("/api/sessions/<int:session_id>/note")
def delete_note(session_id):
    try:
        result = db.get_mongo().workout_notes.delete_one({"session_id": session_id})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    if result.deleted_count == 0:
        return jsonify({"error": "note not found"}), 404
    return jsonify({"deleted": session_id})


# ============================================================
# SUMMARIES (MySQL and MongoDB)
# ============================================================
PR_LIFTS = ("Bench Press", "Squat", "Deadlift")


def read_dates(args):
    """Read optional start and end (YYYY-MM-DD) from query params.
    Returns (start, end, error)."""
    try:
        start = date.fromisoformat(args["start"]) if args.get("start") else None
        end = date.fromisoformat(args["end"]) if args.get("end") else None
    except ValueError:
        return None, None, "start and end must be YYYY-MM-DD"
    return start, end, None


def add_bodyweight_volume(user_id, rows):
    """Add body weight to each session's volume.
    total_volume_kg = volume_kg + body weight on that day * bodyweight_reps.
    Loads the user's weigh ins from MongoDB once (user_date_unique index),
    then finds the latest one on or before each session date."""
    days, weights = [], []
    if rows:
        last_day = max(r["session_date"] for r in rows)
        docs = db.get_mongo().body_metrics.find(
            {"user_id": user_id,
             "weight_kg": {"$exists": True},
             "date": {"$lte": datetime(last_day.year, last_day.month, last_day.day)}},
            {"_id": 0, "date": 1, "weight_kg": 1},
        ).sort("date", 1)
        for d in docs:
            days.append(d["date"].date())
            weights.append(d["weight_kg"])

    for r in rows:
        i = bisect_right(days, r["session_date"]) - 1
        body_weight = weights[i] if i >= 0 else 0
        r["volume_kg"] = float(r["volume_kg"])
        r["bodyweight_reps"] = int(r["bodyweight_reps"])
        r["total_volume_kg"] = round(r["volume_kg"] + body_weight * r["bodyweight_reps"], 1)
    return rows


def period_key(day, period):
    if period == "week":
        return (day - timedelta(days=day.weekday())).isoformat()   # Monday
    if period == "month":
        return day.strftime("%Y-%m")
    return str(day.year)


# ------------------------------------------------------------
# Summary: volume and workout count by week, month, or year
# Required query param:
#   user_id
# Optional query params:
#   period   week (default), month, or year. Weeks start Monday.
#   start, end   YYYY-MM-DD, both days included
# Reads the session_volume view (sessions, sets, exercises) and
# adds body weight from MongoDB for bodyweight exercises.
# Oldest period first, for a chart.
# ------------------------------------------------------------
@app.get("/api/summary/volume")
def volume_summary():
    user_id = request.args.get("user_id", type=int)
    if user_id is None:
        return jsonify({"error": "user_id is required"}), 400
    period = request.args.get("period", "week")
    if period not in ("week", "month", "year"):
        return jsonify({"error": "period must be week, month, or year"}), 400
    start, end, error = read_dates(request.args)
    if error:
        return jsonify({"error": error}), 400

    sql = """
        SELECT session_id, session_date, duration_sec, set_count,
               volume_kg, bodyweight_reps
        FROM session_volume
        WHERE user_id = %s AND duration_sec IS NOT NULL
    """
    params = [user_id]
    if start:
        sql += " AND started_at >= %s"
        params.append(start)
    if end:
        sql += " AND started_at < %s"
        params.append(end + timedelta(days=1))
    sql += " ORDER BY started_at"

    try:
        with db.get_mysql().cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        add_bodyweight_volume(user_id, rows)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    groups = {}
    for r in rows:
        key = period_key(r["session_date"], period)
        g = groups.setdefault(key, {"period": key, "workouts": 0, "sets": 0,
                                    "volume_kg": 0.0, "duration_min": 0})
        g["workouts"] += 1
        g["sets"] += int(r["set_count"])
        g["volume_kg"] += r["total_volume_kg"]
        g["duration_min"] += round((r["duration_sec"] or 0) / 60)

    result = sorted(groups.values(), key=lambda g: g["period"])
    for g in result:
        g["volume_kg"] = round(g["volume_kg"], 1)
    return jsonify({"period": period, "rows": result})


# ------------------------------------------------------------
# Summary: personal bests for Bench Press, Squat, and Deadlift
# Required query param:
#   user_id
# For each lift it returns two results. Joins sets, sessions, and exercises.
#   1. Heaviest weight ever lifted, with its reps and first date.
#   2. Best estimated 1 rep max (Epley: weight x (1 + reps / 30),
#      or just the weight for a single rep). This can come from a
#      lighter set with more reps, so it is ranked separately.
# ------------------------------------------------------------
@app.get("/api/summary/prs")
def personal_bests():
    user_id = request.args.get("user_id", type=int)
    if user_id is None:
        return jsonify({"error": "user_id is required"}), 400

    sql = """
        SELECT exercise_name, weight_kg, reps, achieved_on, session_id,
               est_1rm_kg, rank_by_weight, rank_by_1rm
        FROM (
            SELECT e.name AS exercise_name, st.weight_kg, st.reps,
                   DATE(s.started_at) AS achieved_on, s.session_id,
                   CASE WHEN st.reps = 1 THEN st.weight_kg
                        ELSE st.weight_kg * (1 + st.reps / 30) END AS est_1rm_kg,
                   ROW_NUMBER() OVER (
                       PARTITION BY e.exercise_id
                       ORDER BY st.weight_kg DESC, st.reps DESC, s.started_at
                   ) AS rank_by_weight,
                   ROW_NUMBER() OVER (
                       PARTITION BY e.exercise_id
                       ORDER BY CASE WHEN st.reps = 1 THEN st.weight_kg
                                     ELSE st.weight_kg * (1 + st.reps / 30) END DESC,
                                s.started_at
                   ) AS rank_by_1rm
            FROM sets st
            JOIN sessions s  ON s.session_id = st.session_id
            JOIN exercises e ON e.exercise_id = st.exercise_id
            WHERE s.user_id = %s AND e.name IN (%s, %s, %s)
        ) ranked
        WHERE rank_by_weight = 1 OR rank_by_1rm = 1
    """
    try:
        with db.get_mysql().cursor() as cur:
            cur.execute(sql, (user_id, *PR_LIFTS))
            rows = cur.fetchall()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    heaviest = {r["exercise_name"]: r for r in rows if r["rank_by_weight"] == 1}
    best_1rm = {r["exercise_name"]: r for r in rows if r["rank_by_1rm"] == 1}

    # Always return all three lifts, in the same order, even if never done
    result = []
    for lift in PR_LIFTS:
        h = heaviest.get(lift)
        b = best_1rm.get(lift)
        result.append({
            "exercise_name": lift,
            "weight_kg": float(h["weight_kg"]) if h else None,
            "reps": h["reps"] if h else None,
            "achieved_on": h["achieved_on"].isoformat() if h else None,
            "session_id": h["session_id"] if h else None,
            "est_1rm_kg": round(float(b["est_1rm_kg"]), 1) if b else None,
            "est_1rm_from": f'{float(b["weight_kg"])} kg x {b["reps"]}' if b else None,
            # Raw numbers for the set behind the estimate, so the frontend can show lb
            "est_1rm_weight_kg": float(b["weight_kg"]) if b else None,
            "est_1rm_reps": b["reps"] if b else None,
            "est_1rm_on": b["achieved_on"].isoformat() if b else None,
        })
    return jsonify(result)


# ------------------------------------------------------------
# Summary: muscle map, sets per muscle in a date range
# Required query param:
#   user_id
# Optional query params:
#   start, end   YYYY-MM-DD, both days included
# Joins muscles, exercise_muscles, sets, and sessions (4 tables).
# Every muscle is listed, with 0 if it was not trained.
# primary_sets counts sets where the muscle was a main target,
# secondary_sets counts sets where it helped.
# ------------------------------------------------------------
@app.get("/api/summary/muscles")
def muscle_map():
    user_id = request.args.get("user_id", type=int)
    if user_id is None:
        return jsonify({"error": "user_id is required"}), 400
    start, end, error = read_dates(request.args)
    if error:
        return jsonify({"error": error}), 400

    # Date filters go in the JOIN, not WHERE, so untrained muscles keep a 0 row
    session_filter = "s.user_id = %s"
    params = [user_id]
    if start:
        session_filter += " AND s.started_at >= %s"
        params.append(start)
    if end:
        session_filter += " AND s.started_at < %s"
        params.append(end + timedelta(days=1))

    sql = f"""
        SELECT m.muscle_id, m.name, m.muscle_group,
               COUNT(CASE WHEN em.role = 'primary'   AND s.session_id IS NOT NULL THEN 1 END) AS primary_sets,
               COUNT(CASE WHEN em.role = 'secondary' AND s.session_id IS NOT NULL THEN 1 END) AS secondary_sets
        FROM muscles m
        LEFT JOIN exercise_muscles em ON em.muscle_id = m.muscle_id
        LEFT JOIN sets st             ON st.exercise_id = em.exercise_id
        LEFT JOIN sessions s          ON s.session_id = st.session_id AND {session_filter}
        GROUP BY m.muscle_id, m.name, m.muscle_group
        ORDER BY FIELD(m.muscle_group, 'chest', 'back', 'shoulders', 'arms', 'core', 'legs'), m.name
    """
    try:
        with db.get_mysql().cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    for r in rows:
        r["primary_sets"] = int(r["primary_sets"])
        r["secondary_sets"] = int(r["secondary_sets"])
        r["total_sets"] = r["primary_sets"] + r["secondary_sets"]
    return jsonify(rows)


# ------------------------------------------------------------
# Summary: sessions that trained one muscle
# Required query param:
#   user_id
# Optional query params:
#   start, end   YYYY-MM-DD, both days included
#   role         primary to count only main target sets
# Used when you click a muscle on the muscle map.
# Joins sessions, sets, exercise_muscles, exercises, and plans.
# ------------------------------------------------------------
@app.get("/api/muscles/<int:muscle_id>/sessions")
def sessions_for_muscle(muscle_id):
    user_id = request.args.get("user_id", type=int)
    if user_id is None:
        return jsonify({"error": "user_id is required"}), 400
    start, end, error = read_dates(request.args)
    if error:
        return jsonify({"error": error}), 400
    role = request.args.get("role")
    if role not in (None, "primary"):
        return jsonify({"error": "role must be primary or left out"}), 400

    sql = """
        SELECT s.session_id, s.started_at, p.name AS plan_name,
               COUNT(*) AS muscle_sets,
               GROUP_CONCAT(DISTINCT e.name ORDER BY e.name SEPARATOR ', ') AS exercises
        FROM sessions s
        JOIN sets st              ON st.session_id = s.session_id
        JOIN exercise_muscles em  ON em.exercise_id = st.exercise_id
        JOIN exercises e          ON e.exercise_id = st.exercise_id
        LEFT JOIN plans p         ON p.plan_id = s.plan_id
        WHERE s.user_id = %s AND em.muscle_id = %s
    """
    params = [user_id, muscle_id]
    if role == "primary":
        sql += " AND em.role = 'primary'"
    if start:
        sql += " AND s.started_at >= %s"
        params.append(start)
    if end:
        sql += " AND s.started_at < %s"
        params.append(end + timedelta(days=1))
    sql += " GROUP BY s.session_id, s.started_at, p.name ORDER BY s.started_at DESC"

    try:
        with db.get_mysql().cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    for r in rows:
        r["started_at"] = r["started_at"].isoformat()
        r["muscle_sets"] = int(r["muscle_sets"])
    return jsonify(rows)

if __name__ == "__main__":
    port = int(os.getenv("FLASK_PORT", "5001"))
    app.run(host="127.0.0.1", port=port, debug=True)
