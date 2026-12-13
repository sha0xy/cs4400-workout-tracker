# CS 4400 Workout Tracker

A full stack workout tracker for CS 4400 Phase IV. Users log timed workouts set by set, build and reuse plans, track body weight and body fat, write notes after each session, and see their progress in charts, personal bests, and a muscle map.

| Part | Technology |
| --- | --- |
| SQL database | MySQL 8 (users, exercises, muscles, plans, sessions, sets) |
| NoSQL database | MongoDB 8 (body metrics, workout notes) |
| Backend | Python, Flask |
| Frontend | React with Vite, React Router, Recharts |

## Where to find each part

| Submission item | Location |
| --- | --- |
| Frontend source code | `frontend/src/` (pages in `pages/`, shared parts in `components/`) |
| Backend source code | `backend/app.py` (all API routes), `backend/db.py` (database connections) |
| SQL schema and setup | `db/mysql/schema.sql` (8 tables, keys, constraints, and the `session_volume` view) |
| SQL seed data | `db/mysql/seed_reference.sql` (muscles and exercises), `db/mysql/seed_activity.py` (users, plans, sessions, sets) |
| NoSQL seed data | `db/mongo/seed_mongo.py` (body_metrics and workout_notes) |
| NoSQL index creation | `db/mongo/seed_mongo.py`, in the "Indexes" section at the end of `main()` |
| Index explain results | `db/mongo/explain_index.py` (script), `docs/index_explain.md` (its saved output) |
| Design document | `docs/` (submitted as a PDF) |
| Presentation slides | `docs/` (submitted as a PDF) |

## Requirements

| Software | Version | Check with |
| --- | --- | --- |
| Python | 3.10 or newer | `python --version` |
| Node.js | 20 or newer | `node --version` |
| MySQL | 8.0.16 or newer (needed for CHECK constraints) | `mysql --version` |
| MongoDB Community | 8.0 | `mongod --version` |

Python packages are listed in `backend/requirements.txt`. Frontend packages are listed in `frontend/package.json`.

### Installing MongoDB on macOS

Homebrew works if your Xcode command line tools are up to date.

```
brew tap mongodb/brew
brew install mongodb-community@8.0
brew services start mongodb-community@8.0
```

If Homebrew says your Xcode is too old, download MongoDB 8.0 directly instead. Go to mongodb.com/try/download/community, pick macOS and the tgz package, then run this.

```
tar -zxvf mongodb-macos-*.tgz
sudo cp mongodb-macos-*/bin/* /usr/local/bin/
mkdir -p ~/data/db
mongod --dbpath ~/data/db
```

Leave that terminal open while you use the app.

## Setup

Run every command from the repo root unless a step says otherwise.

### 1. Settings

```
cp .env.example .env
```

Open `.env` and set `MYSQL_PASSWORD` to your MySQL password. The other defaults work for a normal local install.

| Setting | Default | Meaning |
| --- | --- | --- |
| `MYSQL_HOST`, `MYSQL_PORT` | `localhost`, `3306` | Where MySQL runs |
| `MYSQL_USER`, `MYSQL_PASSWORD` | `root`, a placeholder | MySQL login. Replace the placeholder with your password. |
| `MYSQL_DATABASE` | `workout_tracker` | Database the schema creates |
| `MONGO_URI` | `mongodb://localhost:27017` | Where MongoDB runs |
| `MONGO_DB` | `workout_tracker` | MongoDB database name |
| `FLASK_PORT` | `5001` | Backend port. Not 5000, which macOS uses for AirPlay. |

### 2. Python packages

```
pip install -r backend/requirements.txt
```

### 3. Build and fill the databases

Run these in this order. Each step depends on the one before it.

```
mysql -u root -p < db/mysql/schema.sql
mysql -u root -p < db/mysql/seed_reference.sql
python db/mysql/seed_activity.py
python db/mongo/seed_mongo.py
```

| Step | What it does |
| --- | --- |
| `schema.sql` | Drops and recreates the `workout_tracker` database with 8 tables and the `session_volume` view |
| `seed_reference.sql` | Adds 19 muscles, 77 exercises, and 175 exercise to muscle links |
| `seed_activity.py` | Adds 3 users, 9 plans, and one year of sessions and sets, ending yesterday |
| `seed_mongo.py` | Adds about 900 body metric documents and 330 workout notes, then creates the indexes |

The data is the same every run, since the scripts use a fixed random seed. Dates are based on the day you run them, so rerun all four steps to get fresh recent data. Running them again also resets anything changed in the app.

### 4. Check the index (optional)

```
python db/mongo/explain_index.py
```

This runs each MongoDB access pattern twice, once forced to scan the whole collection and once with its index. It prints how many keys and documents each run examined, and saves the tables to `docs/index_explain.md`.

### 5. Frontend packages

```
cd frontend
npm install
```

## Running the app

Use two terminals, and keep MongoDB and MySQL running.

Terminal 1, the backend:

```
python backend/app.py
```

Terminal 2, the frontend:

```
cd frontend
npm run dev
```

Open http://localhost:5173. The green MySQL and MongoDB badges in the top right mean both databases are connected. Pick a user in the top bar.

To check the backend alone, open http://127.0.0.1:5001/api/health. It shows the row and document counts from both databases.

## Pages

| Page | What it does | Data |
| --- | --- | --- |
| Dashboard | This week's totals, volume and workouts by week, month, or year, personal bests with estimated 1 rep max, body weight and body fat trends, recent notes | MySQL and MongoDB |
| Log Session | Start a timer with or without a plan, log and edit sets, add exercises, stop, update the plan or save a new one, add a note | MySQL, note in MongoDB |
| History | Filter workouts by date, open one to edit its time, sets, or note, save it as a plan, or delete it | MySQL, note in MongoDB |
| Muscle Map | Sets per muscle for a date range, all sets or main target only, click a muscle to list the sessions that trained it | MySQL |
| Body Metrics | Log or edit weight, body fat, and waist for a day, delete entries | MongoDB |
| Plans | Create, edit, reorder, and delete plans, start a workout from one | MySQL |

Users with imperial units see pounds and inches. The database always stores kilograms and centimeters.

## Database design

### MySQL tables

| Table | Holds | Links to |
| --- | --- | --- |
| `users` | Name, height, metric or imperial | |
| `muscles` | 19 muscles in 6 groups | |
| `exercises` | 77 exercises, each machine, free weight, or bodyweight | |
| `exercise_muscles` | Which muscles each exercise works, primary or secondary | exercises, muscles |
| `plans` | A saved workout owned by a user | users |
| `plan_exercises` | Exercises in a plan, in order, with target sets and reps | plans, exercises |
| `sessions` | One workout with start time and duration | users, plans (optional) |
| `sets` | One set with weight and reps | sessions, exercises |

The `session_volume` view adds up set count, exercise count, and volume for each session.

### MongoDB collections

| Collection | One document is | Index | Access pattern |
| --- | --- | --- | --- |
| `body_metrics` | One user's measurements for one day | `user_date_unique` on `user_id`, `date` (unique) | One user's metrics in a date range, used by the trend charts and body weight volume |
| `workout_notes` | The note for one session | `session_unique` on `session_id` (unique) | The note for one session, used by session detail and delete cleanup |
| `workout_notes` | | `user_date_desc` on `user_id`, `date` descending | One user's newest notes, used by Recent notes |

MongoDB has no foreign keys to MySQL. The backend checks that a user exists before saving metrics, copies the user and date from MySQL when saving a note, and deletes a session's note itself when the session is deleted.

## API routes

All routes start with `/api` and return JSON. Weights are in kilograms.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/health` | Row and document counts from both databases |
| GET | `/users` | All users for the user picker |
| GET | `/exercises?name=&category=` | Search exercises |
| GET | `/plans?user_id=` | A user's plans |
| GET | `/plans/<id>` | One plan with its exercises |
| POST | `/plans` | Create a plan |
| PUT | `/plans/<id>` | Rename a plan or replace its exercises |
| DELETE | `/plans/<id>` | Delete a plan. Its sessions are kept. |
| GET | `/sessions?user_id=&start=&end=` | Workout history |
| GET | `/sessions/running?user_id=` | The running session. Also closes sessions left running over 24 hours. |
| POST | `/sessions` | Start a session |
| POST | `/sessions/<id>/stop` | Stop the timer and report whether the plan changed |
| GET | `/sessions/<id>` | One session with its sets and note |
| PUT | `/sessions/<id>` | Edit start time or duration |
| DELETE | `/sessions/<id>` | Delete a session, its sets, and its note |
| POST | `/sessions/<id>/save-as-plan` | Save a session as a new plan, or update a plan to match it |
| POST | `/sessions/<id>/sets` | Add a set |
| PUT | `/sets/<id>` | Edit a set |
| DELETE | `/sets/<id>` | Delete a set |
| GET | `/metrics?user_id=&start=&end=` | Body metrics in a date range |
| GET | `/metrics/latest?user_id=&date=` | Latest entry on or before a day |
| POST | `/metrics` | Log a day. Replaces that day's entry. |
| DELETE | `/metrics?user_id=&date=` | Delete a day's entry |
| GET | `/notes?user_id=&limit=&start=&end=` | A user's notes, newest first |
| PUT | `/sessions/<id>/note` | Add or replace a session's note |
| DELETE | `/sessions/<id>/note` | Delete a session's note |
| GET | `/summary/volume?user_id=&period=&start=&end=` | Volume and workouts by week, month, or year |
| GET | `/summary/prs?user_id=` | Personal bests and estimated 1 rep max |
| GET | `/summary/muscles?user_id=&start=&end=` | Sets per muscle |
| GET | `/muscles/<id>/sessions?user_id=&start=&end=&role=` | Sessions that trained one muscle |

## Troubleshooting

| Problem | Fix |
| --- | --- |
| Frontend says "Cannot reach the backend" | Start `python backend/app.py` and check that `FLASK_PORT` is 5001 |
| MongoDB badge is red | Start MongoDB with `brew services start mongodb-community@8.0` or `mongod --dbpath ~/data/db` |
| MySQL login error mentioning `cryptography` | Run `pip install -r backend/requirements.txt` again |
| `npm run dev` fails with "Cannot find native binding" | In `frontend`, delete `node_modules` and `package-lock.json`, then run `npm install` |
| Vite says port 5173 is in use | Close the other app on that port. The backend only accepts requests from port 5173. |
| Charts show no recent data | Rerun the four setup scripts in step 3. Seed data ends the day before you run them. |
