"""
CS 4400 Phase IV Workout Tracker
MongoDB seed data and indexes: body_metrics and workout_notes.

Run after the MySQL scripts (it reads user ids and session ids from MySQL):
    pip install pymongo pymysql python-dotenv
    python db/mongo/seed_mongo.py

It reads both database logins from the .env file in the repo root.
It drops and rebuilds both collections, so it is safe to run more than once.
"""

import os
import random
from datetime import datetime, timedelta
from pathlib import Path

import pymysql
from dotenv import load_dotenv
from pymongo import ASCENDING, DESCENDING, MongoClient

# ------------------------------------------------------------
# Settings
# ------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")

RANDOM_SEED = 4400
random.seed(RANDOM_SEED)

METRIC_LOG_CHANCE = 0.85    # most days have a weigh in
NOTE_CHANCE = 0.60          # most sessions have a note

# How each user's body changes over the year (start value, end value).
# Keyed by name so it lines up with seed_activity.py.
BODY_PLANS = {
    "Alex Kim":   {"weight_kg": (78.0, 81.0), "body_fat_pct": (16.0, 15.0), "waist_cm": (82.0, 82.5)},
    "Jordan Lee": {"weight_kg": (72.0, 66.0), "body_fat_pct": (28.0, 22.0), "waist_cm": (88.0, 80.0)},
    "Sam Rivera": {"weight_kg": (92.0, 90.0), "body_fat_pct": (14.0, 12.0), "waist_cm": (86.0, 84.0)},
}

NOTE_TEXTS = {
    "good": [
        "Felt strong today. Weights moved fast.",
        "Great session. Hit every rep.",
        "Good energy, slept well last night.",
        "Easy warm up, top sets felt smooth.",
        "Best workout this week.",
    ],
    "ok": [
        "Normal session. Nothing special.",
        "Started slow but got better.",
        "Okay workout. A bit rushed.",
        "Solid but not great.",
        "Gym was busy, had to wait for equipment.",
    ],
    "bad": [
        "Tired today. Cut the last sets short.",
        "Low energy, did not sleep well.",
        "Still sore from last session.",
        "Rough one. Weights felt heavy.",
        "Struggled with form on the main lift.",
    ],
}
EXTRA_TAGS = ["new pr", "deload", "short on time", "with friend", "new gym", "music helped"]


# ------------------------------------------------------------
# Helpers
# ------------------------------------------------------------
def mysql_connect():
    return pymysql.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "workout_tracker"),
    )


def blend(start, end, fraction, noise):
    """Value on the straight line from start to end, plus a little noise."""
    return round(start + (end - start) * fraction + random.uniform(-noise, noise), 1)


def make_metrics(user_id, name, first_day, last_day):
    """One document per logged day. Shape varies on purpose."""
    plan = BODY_PLANS[name]
    total_days = (last_day - first_day).days or 1
    docs = []
    day = first_day
    while day <= last_day:
        if random.random() < METRIC_LOG_CHANCE:
            fraction = (day - first_day).days / total_days
            doc = {
                "user_id": user_id,
                "date": datetime(day.year, day.month, day.day),
                "weight_kg": blend(*plan["weight_kg"], fraction, 0.5),
            }
            # Body fat from a smart scale, not every day
            if random.random() < 0.7:
                doc["body_fat_pct"] = blend(*plan["body_fat_pct"], fraction, 0.4)
            # Waist is measured about once a week (Mondays)
            if day.weekday() == 0:
                doc["waist_cm"] = blend(*plan["waist_cm"], fraction, 0.5)
            docs.append(doc)
        day += timedelta(days=1)
    return docs


def make_note(session_id, user_id, started_at):
    """A note for one session. Some notes have tags, some do not."""
    mood = random.choices(["good", "ok", "bad"], weights=[4, 4, 2])[0]
    feeling = {"good": random.randint(4, 5), "ok": 3, "bad": random.randint(1, 2)}[mood]
    soreness = max(1, min(5, 6 - feeling + random.randint(-1, 1)))
    doc = {
        "session_id": session_id,
        "user_id": user_id,
        "date": started_at,
        "feeling": feeling,
        "soreness": soreness,
        "text": random.choice(NOTE_TEXTS[mood]),
    }
    if random.random() < 0.3:
        choices = EXTRA_TAGS if mood == "good" else [t for t in EXTRA_TAGS if t != "new pr"]
        doc["tags"] = random.sample(choices, random.randint(1, 2))
    return doc


# ------------------------------------------------------------
# Main
# ------------------------------------------------------------
def main():
    # Read users and sessions from MySQL
    conn = mysql_connect()
    cur = conn.cursor()
    cur.execute("SELECT user_id, name FROM users ORDER BY user_id")
    users = cur.fetchall()
    cur.execute("SELECT session_id, user_id, started_at FROM sessions ORDER BY session_id")
    sessions = cur.fetchall()
    cur.execute("SELECT MIN(DATE(started_at)), MAX(DATE(started_at)) FROM sessions")
    first_day, last_day = cur.fetchone()
    cur.close()
    conn.close()

    if not sessions:
        raise SystemExit("No sessions found. Run db/mysql/seed_activity.py first.")

    client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
    db = client[os.getenv("MONGO_DB", "workout_tracker")]

    # Start fresh
    db.body_metrics.drop()
    db.workout_notes.drop()

    # body_metrics
    metric_docs = []
    for user_id, name in users:
        if name in BODY_PLANS:
            metric_docs.extend(make_metrics(user_id, name, first_day, last_day))
    db.body_metrics.insert_many(metric_docs)

    # workout_notes
    note_docs = [
        make_note(session_id, user_id, started_at)
        for session_id, user_id, started_at in sessions
        if random.random() < NOTE_CHANCE
    ]
    db.workout_notes.insert_many(note_docs)

    # Indexes
    # 1. Metrics for one user over a date range (trend chart, body weight lookup).
    #    Unique also enforces one entry per user per day.
    db.body_metrics.create_index(
        [("user_id", ASCENDING), ("date", ASCENDING)],
        unique=True, name="user_date_unique",
    )
    # 2. Find the note for one session (session page, delete cleanup).
    db.workout_notes.create_index(
        [("session_id", ASCENDING)], unique=True, name="session_unique",
    )
    # 3. A user's notes, newest first (notes history, soreness over time).
    db.workout_notes.create_index(
        [("user_id", ASCENDING), ("date", DESCENDING)], name="user_date_desc",
    )

    print(f"Seeded MongoDB from {first_day} to {last_day}")
    print(f"  body_metrics: {db.body_metrics.count_documents({})}")
    print(f"  workout_notes: {db.workout_notes.count_documents({})}")
    print("  indexes created: user_date_unique, session_unique, user_date_desc")


if __name__ == "__main__":
    main()
