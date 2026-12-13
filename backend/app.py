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
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    # Convert MySQL types to plain JSON values
    for row in rows:
        row["started_at"] = row["started_at"].isoformat()
        row["session_date"] = row["session_date"].isoformat()
        row["volume_kg"] = float(row["volume_kg"])
        row["bodyweight_reps"] = int(row["bodyweight_reps"])

    return jsonify(rows)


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
        doc[field] = round(float(value), 1)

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

if __name__ == "__main__":
    port = int(os.getenv("FLASK_PORT", "5001"))
    app.run(host="127.0.0.1", port=port, debug=True)
