"""
CS 4400 Phase IV Workout Tracker
Shows how the MongoDB indexes change data access, using explain().

Run after seed_mongo.py:
    python db/mongo/explain_index.py

For each access pattern it runs the SAME query twice:
  1. forced to scan the whole collection (hint $natural)
  2. using the index
and prints the plan stages, documents returned, keys examined,
and documents examined. It also saves the results to docs/index_explain.md.
"""

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")

USER_ID = 2           # Jordan Lee
RANGE_DAYS = 90       # last 90 days of metrics
NOTES_LIMIT = 10      # 10 newest notes


def plan_stages(plan):
    """Walk the winning plan tree and list stage names, top to bottom."""
    if "queryPlan" in plan:          # newer MongoDB wraps the plan
        plan = plan["queryPlan"]
    stages = []
    while plan:
        stages.append(plan.get("stage", "?"))
        if "inputStage" in plan:
            plan = plan["inputStage"]
        elif plan.get("inputStages"):
            plan = plan["inputStages"][0]
        else:
            plan = None
    return " > ".join(stages)


def explain_find(db, collection, query_filter, sort, hint, limit=0):
    command = {"find": collection, "filter": query_filter, "sort": sort, "hint": hint}
    if limit:
        command["limit"] = limit
    result = db.command("explain", command, verbosity="executionStats")
    stats = result["executionStats"]
    return {
        "plan": plan_stages(result["queryPlanner"]["winningPlan"]),
        "returned": stats["nReturned"],
        "keys": stats["totalKeysExamined"],
        "docs": stats["totalDocsExamined"],
        "ms": stats["executionTimeMillis"],
    }


def main():
    client = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"))
    db = client[os.getenv("MONGO_DB", "workout_tracker")]

    total_metrics = db.body_metrics.count_documents({})
    total_notes = db.workout_notes.count_documents({})
    if total_metrics == 0:
        raise SystemExit("No data found. Run db/mongo/seed_mongo.py first.")

    latest = db.body_metrics.find_one({"user_id": USER_ID}, sort=[("date", -1)])["date"]
    start = latest - timedelta(days=RANGE_DAYS)

    patterns = [
        {
            "name": "Pattern 1: one user's body metrics in a date range (trend chart)",
            "collection": "body_metrics",
            "filter": {"user_id": USER_ID, "date": {"$gte": start, "$lte": latest}},
            "sort": {"date": 1},
            "index": "user_date_unique",
            "limit": 0,
            "total": total_metrics,
        },
        {
            "name": f"Pattern 2: one user's {NOTES_LIMIT} newest workout notes (notes history)",
            "collection": "workout_notes",
            "filter": {"user_id": USER_ID},
            "sort": {"date": -1},
            "index": "user_date_desc",
            "limit": NOTES_LIMIT,
            "total": total_notes,
        },
    ]

    lines = ["# MongoDB index explain results", ""]
    for p in patterns:
        no_index = explain_find(db, p["collection"], p["filter"], p["sort"], {"$natural": 1}, p["limit"])
        with_index = explain_find(db, p["collection"], p["filter"], p["sort"], p["index"], p["limit"])

        block = [
            f"## {p['name']}",
            "",
            f"Collection `{p['collection']}` has {p['total']} documents. Index `{p['index']}`.",
            "",
            f"Filter `{p['filter']}`, sort `{p['sort']}`" + (f", limit {p['limit']}" if p["limit"] else ""),
            "",
            "| Run | Plan stages | Returned | Keys examined | Docs examined | Time (ms) |",
            "| --- | --- | --- | --- | --- | --- |",
            f"| No index | {no_index['plan']} | {no_index['returned']} | {no_index['keys']} | {no_index['docs']} | {no_index['ms']} |",
            f"| With index | {with_index['plan']} | {with_index['returned']} | {with_index['keys']} | {with_index['docs']} | {with_index['ms']} |",
            "",
        ]
        lines.extend(block)
        print("\n".join(block))

    out = REPO_ROOT / "docs" / "index_explain.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines))
    print(f"Saved to {out}")


if __name__ == "__main__":
    main()
