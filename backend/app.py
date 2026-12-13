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


@app.get("/api/exercises")
def get_exercises():
    name = request.args.get("name")
    category = request.args.get("category")

    sql = "SELECT exercise_id, name, category FROM exercises WHERE 1=1"
    params = []

    if name:
        sql += " AND name LIKE %s"
        params.append(f"%{name}%")
    if category:
        sql += " AND category = %s"
        params.append(category)

    sql += " ORDER BY name"
    
    with db.get_mysql().cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
    return jsonify(rows)

if __name__ == "__main__":
    port = int(os.getenv("FLASK_PORT", "5001"))
    app.run(host="127.0.0.1", port=port, debug=True)
