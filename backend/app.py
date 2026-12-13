"""
Flask backend for the CS 4400 Phase IV Workout Tracker.

Run from the repo root:
    pip install -r backend/requirements.txt
    python backend/app.py
"""

import os

from flask import Flask, jsonify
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


if __name__ == "__main__":
    port = int(os.getenv("FLASK_PORT", "5001"))
    app.run(host="127.0.0.1", port=port, debug=True)
