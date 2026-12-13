-- CS 4400 Phase IV Workout Tracker
-- MySQL schema: 8 tables and 1 view
-- Needs MySQL 8.0.16 or newer (for CHECK constraints)
-- Units: weights are stored in kg, heights in cm. The app converts for display.

DROP DATABASE IF EXISTS workout_tracker;
CREATE DATABASE workout_tracker;
USE workout_tracker;

-- ------------------------------------------------------------
-- users: people picked from the user picker (no logins)
-- ------------------------------------------------------------
CREATE TABLE users (
    user_id      INT AUTO_INCREMENT PRIMARY KEY,
    name         VARCHAR(50)  NOT NULL,
    height_cm    DECIMAL(5,1) NULL,
    unit_system  ENUM('metric', 'imperial') NOT NULL DEFAULT 'metric',
    created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_users_name UNIQUE (name),
    CONSTRAINT ck_users_height CHECK (height_cm IS NULL OR height_cm > 0)
);

-- ------------------------------------------------------------
-- muscles: fixed list used by the muscle map
-- ------------------------------------------------------------
CREATE TABLE muscles (
    muscle_id     INT AUTO_INCREMENT PRIMARY KEY,
    name          VARCHAR(50) NOT NULL,
    muscle_group  ENUM('chest', 'back', 'shoulders', 'arms', 'core', 'legs') NOT NULL,
    CONSTRAINT uq_muscles_name UNIQUE (name)
);

-- ------------------------------------------------------------
-- exercises: shared list for all users
-- ------------------------------------------------------------
CREATE TABLE exercises (
    exercise_id  INT AUTO_INCREMENT PRIMARY KEY,
    name         VARCHAR(100) NOT NULL,
    category     ENUM('machine', 'free_weight', 'bodyweight') NOT NULL,
    CONSTRAINT uq_exercises_name UNIQUE (name)
);

-- ------------------------------------------------------------
-- exercise_muscles: which muscles each exercise works
-- ------------------------------------------------------------
CREATE TABLE exercise_muscles (
    exercise_id  INT NOT NULL,
    muscle_id    INT NOT NULL,
    role         ENUM('primary', 'secondary') NOT NULL,
    PRIMARY KEY (exercise_id, muscle_id),
    CONSTRAINT fk_em_exercise FOREIGN KEY (exercise_id)
        REFERENCES exercises (exercise_id) ON DELETE CASCADE,
    CONSTRAINT fk_em_muscle FOREIGN KEY (muscle_id)
        REFERENCES muscles (muscle_id) ON DELETE RESTRICT
);

-- ------------------------------------------------------------
-- plans: a saved workout template owned by one user
-- ------------------------------------------------------------
CREATE TABLE plans (
    plan_id     INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT NOT NULL,
    name        VARCHAR(100) NOT NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_plans_user_name UNIQUE (user_id, name),
    CONSTRAINT fk_plans_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE
);

-- ------------------------------------------------------------
-- plan_exercises: exercises in a plan, in order, with targets
-- ------------------------------------------------------------
CREATE TABLE plan_exercises (
    plan_exercise_id  INT AUTO_INCREMENT PRIMARY KEY,
    plan_id           INT NOT NULL,
    exercise_id       INT NOT NULL,
    position          INT NOT NULL,
    target_sets       INT NOT NULL,
    target_reps       INT NOT NULL,
    CONSTRAINT uq_pe_plan_position UNIQUE (plan_id, position),
    CONSTRAINT ck_pe_position CHECK (position > 0),
    CONSTRAINT ck_pe_sets CHECK (target_sets > 0),
    CONSTRAINT ck_pe_reps CHECK (target_reps > 0),
    CONSTRAINT fk_pe_plan FOREIGN KEY (plan_id)
        REFERENCES plans (plan_id) ON DELETE CASCADE,
    CONSTRAINT fk_pe_exercise FOREIGN KEY (exercise_id)
        REFERENCES exercises (exercise_id) ON DELETE RESTRICT
);

-- ------------------------------------------------------------
-- sessions: one workout, timed with start and stop
-- duration_sec is NULL while the session is still running
-- ------------------------------------------------------------
CREATE TABLE sessions (
    session_id    INT AUTO_INCREMENT PRIMARY KEY,
    user_id       INT NOT NULL,
    plan_id       INT NULL,
    started_at    DATETIME NOT NULL,
    duration_sec  INT NULL,
    CONSTRAINT ck_sessions_duration CHECK (duration_sec IS NULL OR duration_sec >= 0),
    CONSTRAINT fk_sessions_user FOREIGN KEY (user_id)
        REFERENCES users (user_id) ON DELETE CASCADE,
    CONSTRAINT fk_sessions_plan FOREIGN KEY (plan_id)
        REFERENCES plans (plan_id) ON DELETE SET NULL,
    INDEX idx_sessions_user_date (user_id, started_at)
);

-- ------------------------------------------------------------
-- sets: one set of one exercise in one session
-- For bodyweight exercises, weight_kg is the ADDED weight (0 if none).
-- ------------------------------------------------------------
CREATE TABLE sets (
    set_id       INT AUTO_INCREMENT PRIMARY KEY,
    session_id   INT NOT NULL,
    exercise_id  INT NOT NULL,
    set_number   INT NOT NULL,
    weight_kg    DECIMAL(6,2) NOT NULL DEFAULT 0,
    reps         INT NOT NULL,
    CONSTRAINT uq_sets_session_exercise_num UNIQUE (session_id, exercise_id, set_number),
    CONSTRAINT ck_sets_number CHECK (set_number > 0),
    CONSTRAINT ck_sets_weight CHECK (weight_kg >= 0),
    CONSTRAINT ck_sets_reps CHECK (reps > 0),
    CONSTRAINT fk_sets_session FOREIGN KEY (session_id)
        REFERENCES sessions (session_id) ON DELETE CASCADE,
    CONSTRAINT fk_sets_exercise FOREIGN KEY (exercise_id)
        REFERENCES exercises (exercise_id) ON DELETE RESTRICT
);

-- ------------------------------------------------------------
-- session_volume: volume and set counts per session
-- volume_kg counts only the weight in the sets table.
-- bodyweight_reps lets Flask add body weight (from MongoDB)
-- for bodyweight exercises: total = volume_kg + body_weight * bodyweight_reps
-- ------------------------------------------------------------
CREATE VIEW session_volume AS
SELECT
    s.session_id,
    s.user_id,
    s.started_at,
    DATE(s.started_at)                     AS session_date,
    s.duration_sec,
    COUNT(st.set_id)                       AS set_count,
    COUNT(DISTINCT st.exercise_id)         AS exercise_count,
    COALESCE(SUM(st.weight_kg * st.reps), 0) AS volume_kg,
    COALESCE(SUM(CASE WHEN e.category = 'bodyweight' THEN st.reps ELSE 0 END), 0)
                                           AS bodyweight_reps
FROM sessions s
LEFT JOIN sets st      ON st.session_id = s.session_id
LEFT JOIN exercises e  ON e.exercise_id = st.exercise_id
GROUP BY s.session_id, s.user_id, s.started_at, s.duration_sec;
