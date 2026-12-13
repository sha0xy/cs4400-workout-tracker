"""
CS 4400 Phase IV Workout Tracker
Activity seed data for MySQL: users, plans, plan_exercises, sessions, sets.

Run after schema.sql and seed_reference.sql:
    pip install pymysql python-dotenv
    python db/mysql/seed_activity.py

It reads the MySQL login from the .env file in the repo root.
It deletes any existing users first (which also removes their plans,
sessions, and sets), so it is safe to run more than once.
"""

import os
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pymysql
from dotenv import load_dotenv

# ------------------------------------------------------------
# Settings
# ------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")

RANDOM_SEED = 4400          # same data every run
DAYS_OF_DATA = 365
KG_PER_LB = 0.45359237

random.seed(RANDOM_SEED)

# Typical working weight in kg for an intermediate lifter.
# For dumbbell lifts this is the weight of one dumbbell.
# For bodyweight lifts this is the ADDED weight.
BASE_WEIGHT_KG = {
    "Bench Press": 80, "Incline Bench Press": 65, "Incline Dumbbell Press": 28,
    "Machine Chest Press": 60, "Dumbbell Fly": 14, "Cable Crossover": 15,
    "Overhead Press": 50, "Dumbbell Shoulder Press": 22, "Arnold Press": 18,
    "Lateral Raise": 10, "Cable Lateral Raise": 8, "Face Pull": 20, "Reverse Pec Deck": 35,
    "Deadlift": 140, "Barbell Row": 70, "Lat Pulldown": 60, "Seated Cable Row": 60,
    "Barbell Curl": 30, "Dumbbell Curl": 14, "Hammer Curl": 14, "Preacher Curl": 25,
    "Tricep Pushdown": 30, "Skull Crusher": 30,
    "Squat": 110, "Front Squat": 80, "Romanian Deadlift": 90, "Leg Press": 160,
    "Hack Squat": 100, "Bulgarian Split Squat": 20, "Walking Lunge": 16, "Goblet Squat": 24,
    "Hip Thrust": 100, "Leg Extension": 55, "Lying Leg Curl": 40, "Seated Leg Curl": 45,
    "Standing Calf Raise": 60, "Seated Calf Raise": 45, "Cable Crunch": 40,
    "Dip": 0, "Pull Up": 0, "Chin Up": 0, "Push Up": 0,
    "Crunch": 0, "Hanging Leg Raise": 0, "Russian Twist": 0,
}

# Exercises used for sessions that do not follow a plan
OFF_PLAN_POOL = [
    ("Dumbbell Fly", 3, 12), ("Preacher Curl", 3, 10), ("Arnold Press", 3, 10),
    ("Walking Lunge", 3, 12), ("Cable Crossover", 3, 15), ("Reverse Pec Deck", 3, 15),
    ("Goblet Squat", 3, 10), ("Russian Twist", 3, 20), ("Hack Squat", 3, 10),
    ("Chin Up", 3, 8),
]

# Each plan is a list of (exercise, target_sets, target_reps)
USERS = [
    {
        "name": "Alex Kim", "height_cm": 178.0, "unit_system": "metric",
        "strength": 1.0,           # multiplies BASE_WEIGHT_KG
        "yearly_gain": 0.18,       # weights go up about 18% over the year
        "per_week": (4, 5),        # sessions per week, picked at random in this range
        "start_hour": 18,          # trains in the evening
        "added_weight": {},        # extra kg for bodyweight lifts
        "plans": {
            "Push": [("Bench Press", 4, 6), ("Incline Dumbbell Press", 3, 10),
                     ("Overhead Press", 3, 8), ("Lateral Raise", 3, 15),
                     ("Tricep Pushdown", 3, 12), ("Dip", 3, 10)],
            "Pull": [("Deadlift", 3, 5), ("Pull Up", 4, 8), ("Barbell Row", 3, 8),
                     ("Face Pull", 3, 15), ("Hammer Curl", 3, 12), ("Barbell Curl", 3, 10)],
            "Legs": [("Squat", 4, 6), ("Romanian Deadlift", 3, 8), ("Leg Press", 3, 12),
                     ("Lying Leg Curl", 3, 12), ("Standing Calf Raise", 4, 15),
                     ("Hanging Leg Raise", 3, 12)],
        },
    },
    {
        "name": "Jordan Lee", "height_cm": 165.0, "unit_system": "imperial",
        "strength": 0.55,          # beginner
        "yearly_gain": 0.45,       # beginners improve fast
        "per_week": (3, 3),
        "start_hour": 7,           # trains in the morning
        "added_weight": {},
        "plans": {
            "Full Body A": [("Squat", 3, 8), ("Bench Press", 3, 8), ("Lat Pulldown", 3, 10),
                            ("Dumbbell Shoulder Press", 3, 10), ("Crunch", 3, 15)],
            "Full Body B": [("Deadlift", 3, 5), ("Machine Chest Press", 3, 10),
                            ("Seated Cable Row", 3, 10), ("Leg Press", 3, 10),
                            ("Dumbbell Curl", 3, 12), ("Push Up", 3, 12)],
        },
    },
    {
        "name": "Sam Rivera", "height_cm": 185.0, "unit_system": "imperial",
        "strength": 1.35,          # advanced
        "yearly_gain": 0.08,       # advanced lifters improve slowly
        "per_week": (4, 4),
        "start_hour": 17,
        "added_weight": {"Pull Up": 20, "Dip": 25},
        "plans": {
            "Upper A": [("Bench Press", 5, 5), ("Pull Up", 4, 6), ("Overhead Press", 3, 6),
                        ("Seated Cable Row", 3, 10), ("Skull Crusher", 3, 10),
                        ("Cable Lateral Raise", 3, 15)],
            "Lower A": [("Squat", 5, 5), ("Romanian Deadlift", 3, 8),
                        ("Bulgarian Split Squat", 3, 10), ("Leg Extension", 3, 12),
                        ("Seated Calf Raise", 4, 15), ("Cable Crunch", 3, 15)],
            "Upper B": [("Incline Bench Press", 4, 8), ("Barbell Row", 4, 8), ("Dip", 3, 10),
                        ("Lat Pulldown", 3, 10), ("Hammer Curl", 3, 12), ("Face Pull", 3, 15)],
            "Lower B": [("Deadlift", 4, 4), ("Front Squat", 3, 6), ("Hip Thrust", 3, 10),
                        ("Seated Leg Curl", 3, 12), ("Standing Calf Raise", 4, 15),
                        ("Hanging Leg Raise", 3, 12)],
        },
    },
]

OFF_PLAN_CHANCE = 0.08      # session with no plan
SWAP_CHANCE = 0.10          # swap one plan exercise for another
DROP_SET_CHANCE = 0.10      # skip the last set of an exercise
SKIP_WEEK_CHANCE = 0.06     # vacation or sick week


# ------------------------------------------------------------
# Helpers
# ------------------------------------------------------------
def connect():
    return pymysql.connect(
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        user=os.getenv("MYSQL_USER", "root"),
        password=os.getenv("MYSQL_PASSWORD", ""),
        database=os.getenv("MYSQL_DATABASE", "workout_tracker"),
        autocommit=False,
    )


def round_weight(kg, unit_system):
    """Round to plates a real person would use.
    Metric users round to 2.5 kg. Imperial users round to 5 lb, stored as kg."""
    if kg <= 0:
        return 0.0
    if unit_system == "metric":
        return max(2.5, round(kg / 2.5) * 2.5)
    lb = max(5, round(kg / KG_PER_LB / 5) * 5)
    return round(lb * KG_PER_LB, 2)


def working_weight(user, exercise, day_index):
    """Weight for this user and exercise on a given day of the year."""
    if exercise in user["added_weight"]:
        base = user["added_weight"][exercise]
    else:
        base = BASE_WEIGHT_KG[exercise] * user["strength"]
    progress = 1 + user["yearly_gain"] * (day_index / DAYS_OF_DATA)
    noise = random.uniform(0.97, 1.03)
    return round_weight(base * progress * noise, user["unit_system"])


def training_days(user, start, end):
    """Pick which days this user trains, week by week."""
    days = []
    week_start = start - timedelta(days=start.weekday())   # back up to Monday
    while week_start <= end:
        if random.random() >= SKIP_WEEK_CHANCE:
            count = random.randint(*user["per_week"])
            for offset in sorted(random.sample(range(7), count)):
                day = week_start + timedelta(days=offset)
                if start <= day <= end:
                    days.append(day)
        week_start += timedelta(days=7)
    return days


# ------------------------------------------------------------
# Main
# ------------------------------------------------------------
def main():
    conn = connect()
    cur = conn.cursor()

    # Clear old activity data and reset ids so they stay the same each run
    cur.execute("DELETE FROM users")
    for table in ("users", "plans", "plan_exercises", "sessions", "sets"):
        cur.execute(f"ALTER TABLE {table} AUTO_INCREMENT = 1")

    cur.execute("SELECT name, exercise_id FROM exercises")
    exercise_ids = dict(cur.fetchall())

    end = date.today() - timedelta(days=1)    # stop at yesterday so no session is in the future
    start = end - timedelta(days=DAYS_OF_DATA - 1)
    totals = {"users": 0, "plans": 0, "sessions": 0, "sets": 0}

    for user in USERS:
        cur.execute(
            "INSERT INTO users (name, height_cm, unit_system) VALUES (%s, %s, %s)",
            (user["name"], user["height_cm"], user["unit_system"]),
        )
        user_id = cur.lastrowid
        totals["users"] += 1

        # Plans and their exercises
        plan_ids = []
        for plan_name, items in user["plans"].items():
            cur.execute("INSERT INTO plans (user_id, name) VALUES (%s, %s)", (user_id, plan_name))
            plan_id = cur.lastrowid
            plan_ids.append((plan_id, items))
            cur.executemany(
                "INSERT INTO plan_exercises (plan_id, exercise_id, position, target_sets, target_reps) "
                "VALUES (%s, %s, %s, %s, %s)",
                [(plan_id, exercise_ids[ex], pos, s, r) for pos, (ex, s, r) in enumerate(items, start=1)],
            )
            totals["plans"] += 1

        # Sessions, rotating through the plans in order
        next_plan = 0
        for day in training_days(user, start, end):
            day_index = (day - start).days

            if random.random() < OFF_PLAN_CHANCE:
                plan_id = None
                items = random.sample(OFF_PLAN_POOL, 4)
            else:
                plan_id, items = plan_ids[next_plan % len(plan_ids)]
                next_plan += 1
                items = list(items)
                if random.random() < SWAP_CHANCE:
                    items[random.randrange(len(items))] = random.choice(OFF_PLAN_POOL)

            started_at = datetime.combine(day, time(user["start_hour"])) + timedelta(
                minutes=random.randint(0, 90)
            )

            # Build the sets for this session
            set_rows = []
            used = set()
            for exercise, target_sets, target_reps in items:
                if exercise in used:          # a swap could repeat an exercise
                    continue
                used.add(exercise)
                weight = working_weight(user, exercise, day_index)
                n_sets = target_sets
                if n_sets > 2 and random.random() < DROP_SET_CHANCE:
                    n_sets -= 1
                for set_number in range(1, n_sets + 1):
                    fatigue = 1 if set_number >= 3 else 0
                    reps = max(1, target_reps + random.randint(-1, 1) - fatigue)
                    set_rows.append((exercise_ids[exercise], set_number, weight, reps))

            duration_sec = 300 + sum(random.randint(150, 210) for _ in set_rows)

            cur.execute(
                "INSERT INTO sessions (user_id, plan_id, started_at, duration_sec) VALUES (%s, %s, %s, %s)",
                (user_id, plan_id, started_at, duration_sec),
            )
            session_id = cur.lastrowid
            cur.executemany(
                "INSERT INTO sets (session_id, exercise_id, set_number, weight_kg, reps) "
                "VALUES (%s, %s, %s, %s, %s)",
                [(session_id, *row) for row in set_rows],
            )
            totals["sessions"] += 1
            totals["sets"] += len(set_rows)

    conn.commit()
    cur.close()
    conn.close()

    print(f"Seeded data from {start} to {end}")
    for key, value in totals.items():
        print(f"  {key}: {value}")


if __name__ == "__main__":
    main()
