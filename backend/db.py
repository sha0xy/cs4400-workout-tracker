"""
Database connections for the Flask backend.

MySQL: one connection per request. It opens the first time a route asks
for it and closes when the request ends.
MongoDB: one shared client for the whole app. PyMongo keeps its own
pool of connections, so it is safe to share.
Both read their settings from the .env file in the repo root.
"""

import os
from pathlib import Path

import pymysql
from dotenv import load_dotenv
from flask import g
from pymongo import MongoClient

REPO_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(REPO_ROOT / ".env")

# ------------------------------------------------------------
# MySQL
# ------------------------------------------------------------
def get_mysql():
    """Return this request's MySQL connection, opening it if needed."""
    if "mysql" not in g:
        g.mysql = pymysql.connect(
            host=os.getenv("MYSQL_HOST", "localhost"),
            port=int(os.getenv("MYSQL_PORT", "3306")),
            user=os.getenv("MYSQL_USER", "root"),
            password=os.getenv("MYSQL_PASSWORD", ""),
            database=os.getenv("MYSQL_DATABASE", "workout_tracker"),
            cursorclass=pymysql.cursors.DictCursor,   # rows come back as dicts
            autocommit=False,
        )
    return g.mysql


def close_mysql(error=None):
    """Close the MySQL connection at the end of a request."""
    conn = g.pop("mysql", None)
    if conn is not None:
        conn.close()


# ------------------------------------------------------------
# MongoDB
# ------------------------------------------------------------
_mongo_client = MongoClient(
    os.getenv("MONGO_URI", "mongodb://localhost:27017"),
    serverSelectionTimeoutMS=3000,   # fail fast if MongoDB is not running
)


def get_mongo():
    """Return the MongoDB database object."""
    return _mongo_client[os.getenv("MONGO_DB", "workout_tracker")]


def init_app(app):
    """Hook database cleanup into the Flask app."""
    app.teardown_appcontext(close_mysql)
