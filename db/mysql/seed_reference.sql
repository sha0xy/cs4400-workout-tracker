-- CS 4400 Phase IV Workout Tracker
-- Reference data: muscles, exercises, and which muscles each exercise works.
-- Run after schema.sql:  mysql -u root -p < db/mysql/seed_reference.sql
-- Personal bests match these exact names: 'Bench Press', 'Squat', 'Deadlift'.

USE workout_tracker;

-- ------------------------------------------------------------
-- Muscles (19)
-- ------------------------------------------------------------
INSERT INTO muscles (name, muscle_group) VALUES
    ('Chest',       'chest'),
    ('Lats',        'back'),
    ('Traps',       'back'),
    ('Rhomboids',   'back'),
    ('Lower Back',  'back'),
    ('Front Delts', 'shoulders'),
    ('Side Delts',  'shoulders'),
    ('Rear Delts',  'shoulders'),
    ('Biceps',      'arms'),
    ('Triceps',     'arms'),
    ('Forearms',    'arms'),
    ('Abs',         'core'),
    ('Obliques',    'core'),
    ('Quads',       'legs'),
    ('Hamstrings',  'legs'),
    ('Glutes',      'legs'),
    ('Calves',      'legs'),
    ('Adductors',   'legs'),
    ('Abductors',   'legs');

-- ------------------------------------------------------------
-- Exercises
-- ------------------------------------------------------------
INSERT INTO exercises (name, category) VALUES
    -- Chest
    ('Bench Press',               'free_weight'),
    ('Incline Bench Press',       'free_weight'),
    ('Decline Bench Press',       'free_weight'),
    ('Dumbbell Bench Press',      'free_weight'),
    ('Incline Dumbbell Press',    'free_weight'),
    ('Dumbbell Fly',              'free_weight'),
    ('Machine Chest Press',       'machine'),
    ('Pec Deck',                  'machine'),
    ('Cable Crossover',           'machine'),
    ('Push Up',                   'bodyweight'),
    ('Dip',                       'bodyweight'),
    -- Back
    ('Deadlift',                  'free_weight'),
    ('Barbell Row',               'free_weight'),
    ('Dumbbell Row',              'free_weight'),
    ('T-Bar Row',                 'free_weight'),
    ('Barbell Shrug',             'free_weight'),
    ('Dumbbell Shrug',            'free_weight'),
    ('Lat Pulldown',              'machine'),
    ('Seated Cable Row',          'machine'),
    ('Straight Arm Pulldown',     'machine'),
    ('Face Pull',                 'machine'),
    ('Pull Up',                   'bodyweight'),
    ('Chin Up',                   'bodyweight'),
    ('Back Extension',            'bodyweight'),
    -- Shoulders
    ('Overhead Press',            'free_weight'),
    ('Dumbbell Shoulder Press',   'free_weight'),
    ('Arnold Press',              'free_weight'),
    ('Lateral Raise',             'free_weight'),
    ('Front Raise',               'free_weight'),
    ('Reverse Fly',               'free_weight'),
    ('Upright Row',               'free_weight'),
    ('Machine Shoulder Press',    'machine'),
    ('Cable Lateral Raise',       'machine'),
    ('Reverse Pec Deck',          'machine'),
    -- Arms
    ('Barbell Curl',              'free_weight'),
    ('Dumbbell Curl',             'free_weight'),
    ('Hammer Curl',               'free_weight'),
    ('Preacher Curl',             'free_weight'),
    ('Incline Dumbbell Curl',     'free_weight'),
    ('Overhead Tricep Extension', 'free_weight'),
    ('Skull Crusher',             'free_weight'),
    ('Close Grip Bench Press',    'free_weight'),
    ('Wrist Curl',                'free_weight'),
    ('Reverse Wrist Curl',        'free_weight'),
    ('Cable Curl',                'machine'),
    ('Tricep Pushdown',           'machine'),
    ('Bench Dip',                 'bodyweight'),
    -- Core
    ('Dumbbell Side Bend',        'free_weight'),
    ('Cable Crunch',              'machine'),
    ('Cable Woodchopper',         'machine'),
    ('Crunch',                    'bodyweight'),
    ('Hanging Leg Raise',         'bodyweight'),
    ('Russian Twist',             'bodyweight'),
    ('Ab Wheel Rollout',          'bodyweight'),
    ('Decline Sit Up',            'bodyweight'),
    -- Legs
    ('Squat',                     'free_weight'),
    ('Front Squat',               'free_weight'),
    ('Romanian Deadlift',         'free_weight'),
    ('Sumo Deadlift',             'free_weight'),
    ('Bulgarian Split Squat',     'free_weight'),
    ('Walking Lunge',             'free_weight'),
    ('Goblet Squat',              'free_weight'),
    ('Hip Thrust',                'free_weight'),
    ('Leg Press',                 'machine'),
    ('Hack Squat',                'machine'),
    ('Smith Machine Squat',       'machine'),
    ('Leg Extension',             'machine'),
    ('Lying Leg Curl',            'machine'),
    ('Seated Leg Curl',           'machine'),
    ('Standing Calf Raise',       'machine'),
    ('Seated Calf Raise',         'machine'),
    ('Hip Adduction Machine',     'machine'),
    ('Hip Abduction Machine',     'machine'),
    ('Bodyweight Squat',          'bodyweight'),
    ('Glute Bridge',              'bodyweight'),
    ('Pistol Squat',              'bodyweight'),
    ('Nordic Curl',               'bodyweight');

-- ------------------------------------------------------------
-- Exercise to muscle links
-- A temporary table lets us write names instead of ids.
-- ------------------------------------------------------------
CREATE TEMPORARY TABLE em_map (
    exercise VARCHAR(100),
    muscle   VARCHAR(50),
    role     ENUM('primary', 'secondary')
);

INSERT INTO em_map (exercise, muscle, role) VALUES
    -- Chest
    ('Bench Press', 'Chest', 'primary'), ('Bench Press', 'Triceps', 'secondary'), ('Bench Press', 'Front Delts', 'secondary'),
    ('Incline Bench Press', 'Chest', 'primary'), ('Incline Bench Press', 'Front Delts', 'secondary'), ('Incline Bench Press', 'Triceps', 'secondary'),
    ('Decline Bench Press', 'Chest', 'primary'), ('Decline Bench Press', 'Triceps', 'secondary'),
    ('Dumbbell Bench Press', 'Chest', 'primary'), ('Dumbbell Bench Press', 'Triceps', 'secondary'), ('Dumbbell Bench Press', 'Front Delts', 'secondary'),
    ('Incline Dumbbell Press', 'Chest', 'primary'), ('Incline Dumbbell Press', 'Front Delts', 'secondary'), ('Incline Dumbbell Press', 'Triceps', 'secondary'),
    ('Dumbbell Fly', 'Chest', 'primary'), ('Dumbbell Fly', 'Front Delts', 'secondary'),
    ('Machine Chest Press', 'Chest', 'primary'), ('Machine Chest Press', 'Triceps', 'secondary'), ('Machine Chest Press', 'Front Delts', 'secondary'),
    ('Pec Deck', 'Chest', 'primary'),
    ('Cable Crossover', 'Chest', 'primary'), ('Cable Crossover', 'Front Delts', 'secondary'),
    ('Push Up', 'Chest', 'primary'), ('Push Up', 'Triceps', 'secondary'), ('Push Up', 'Front Delts', 'secondary'), ('Push Up', 'Abs', 'secondary'),
    ('Dip', 'Chest', 'primary'), ('Dip', 'Triceps', 'primary'), ('Dip', 'Front Delts', 'secondary'),
    -- Back
    ('Deadlift', 'Hamstrings', 'primary'), ('Deadlift', 'Glutes', 'primary'), ('Deadlift', 'Lower Back', 'primary'),
    ('Deadlift', 'Traps', 'secondary'), ('Deadlift', 'Quads', 'secondary'), ('Deadlift', 'Forearms', 'secondary'), ('Deadlift', 'Lats', 'secondary'),
    ('Barbell Row', 'Lats', 'primary'), ('Barbell Row', 'Rhomboids', 'primary'), ('Barbell Row', 'Rear Delts', 'secondary'), ('Barbell Row', 'Biceps', 'secondary'), ('Barbell Row', 'Lower Back', 'secondary'),
    ('Dumbbell Row', 'Lats', 'primary'), ('Dumbbell Row', 'Rhomboids', 'secondary'), ('Dumbbell Row', 'Biceps', 'secondary'),
    ('T-Bar Row', 'Lats', 'primary'), ('T-Bar Row', 'Rhomboids', 'primary'), ('T-Bar Row', 'Biceps', 'secondary'), ('T-Bar Row', 'Rear Delts', 'secondary'),
    ('Barbell Shrug', 'Traps', 'primary'), ('Barbell Shrug', 'Forearms', 'secondary'),
    ('Dumbbell Shrug', 'Traps', 'primary'), ('Dumbbell Shrug', 'Forearms', 'secondary'),
    ('Lat Pulldown', 'Lats', 'primary'), ('Lat Pulldown', 'Biceps', 'secondary'), ('Lat Pulldown', 'Rhomboids', 'secondary'),
    ('Seated Cable Row', 'Rhomboids', 'primary'), ('Seated Cable Row', 'Lats', 'primary'), ('Seated Cable Row', 'Biceps', 'secondary'), ('Seated Cable Row', 'Rear Delts', 'secondary'),
    ('Straight Arm Pulldown', 'Lats', 'primary'),
    ('Face Pull', 'Rear Delts', 'primary'), ('Face Pull', 'Rhomboids', 'secondary'), ('Face Pull', 'Traps', 'secondary'),
    ('Pull Up', 'Lats', 'primary'), ('Pull Up', 'Biceps', 'secondary'), ('Pull Up', 'Rhomboids', 'secondary'),
    ('Chin Up', 'Lats', 'primary'), ('Chin Up', 'Biceps', 'primary'),
    ('Back Extension', 'Lower Back', 'primary'), ('Back Extension', 'Glutes', 'secondary'), ('Back Extension', 'Hamstrings', 'secondary'),
    -- Shoulders
    ('Overhead Press', 'Front Delts', 'primary'), ('Overhead Press', 'Side Delts', 'secondary'), ('Overhead Press', 'Triceps', 'secondary'), ('Overhead Press', 'Traps', 'secondary'),
    ('Dumbbell Shoulder Press', 'Front Delts', 'primary'), ('Dumbbell Shoulder Press', 'Side Delts', 'secondary'), ('Dumbbell Shoulder Press', 'Triceps', 'secondary'),
    ('Arnold Press', 'Front Delts', 'primary'), ('Arnold Press', 'Side Delts', 'primary'), ('Arnold Press', 'Triceps', 'secondary'),
    ('Lateral Raise', 'Side Delts', 'primary'), ('Lateral Raise', 'Traps', 'secondary'),
    ('Front Raise', 'Front Delts', 'primary'),
    ('Reverse Fly', 'Rear Delts', 'primary'), ('Reverse Fly', 'Rhomboids', 'secondary'),
    ('Upright Row', 'Side Delts', 'primary'), ('Upright Row', 'Traps', 'primary'), ('Upright Row', 'Biceps', 'secondary'),
    ('Machine Shoulder Press', 'Front Delts', 'primary'), ('Machine Shoulder Press', 'Side Delts', 'secondary'), ('Machine Shoulder Press', 'Triceps', 'secondary'),
    ('Cable Lateral Raise', 'Side Delts', 'primary'),
    ('Reverse Pec Deck', 'Rear Delts', 'primary'), ('Reverse Pec Deck', 'Rhomboids', 'secondary'),
    -- Arms
    ('Barbell Curl', 'Biceps', 'primary'), ('Barbell Curl', 'Forearms', 'secondary'),
    ('Dumbbell Curl', 'Biceps', 'primary'), ('Dumbbell Curl', 'Forearms', 'secondary'),
    ('Hammer Curl', 'Biceps', 'primary'), ('Hammer Curl', 'Forearms', 'primary'),
    ('Preacher Curl', 'Biceps', 'primary'),
    ('Incline Dumbbell Curl', 'Biceps', 'primary'),
    ('Overhead Tricep Extension', 'Triceps', 'primary'),
    ('Skull Crusher', 'Triceps', 'primary'),
    ('Close Grip Bench Press', 'Triceps', 'primary'), ('Close Grip Bench Press', 'Chest', 'secondary'), ('Close Grip Bench Press', 'Front Delts', 'secondary'),
    ('Wrist Curl', 'Forearms', 'primary'),
    ('Reverse Wrist Curl', 'Forearms', 'primary'),
    ('Cable Curl', 'Biceps', 'primary'),
    ('Tricep Pushdown', 'Triceps', 'primary'),
    ('Bench Dip', 'Triceps', 'primary'), ('Bench Dip', 'Front Delts', 'secondary'),
    -- Core
    ('Dumbbell Side Bend', 'Obliques', 'primary'),
    ('Cable Crunch', 'Abs', 'primary'),
    ('Cable Woodchopper', 'Obliques', 'primary'), ('Cable Woodchopper', 'Abs', 'secondary'),
    ('Crunch', 'Abs', 'primary'),
    ('Hanging Leg Raise', 'Abs', 'primary'), ('Hanging Leg Raise', 'Obliques', 'secondary'),
    ('Russian Twist', 'Obliques', 'primary'), ('Russian Twist', 'Abs', 'secondary'),
    ('Ab Wheel Rollout', 'Abs', 'primary'), ('Ab Wheel Rollout', 'Lats', 'secondary'),
    ('Decline Sit Up', 'Abs', 'primary'),
    -- Legs
    ('Squat', 'Quads', 'primary'), ('Squat', 'Glutes', 'primary'), ('Squat', 'Adductors', 'secondary'), ('Squat', 'Hamstrings', 'secondary'), ('Squat', 'Lower Back', 'secondary'),
    ('Front Squat', 'Quads', 'primary'), ('Front Squat', 'Glutes', 'secondary'), ('Front Squat', 'Abs', 'secondary'),
    ('Romanian Deadlift', 'Hamstrings', 'primary'), ('Romanian Deadlift', 'Glutes', 'primary'), ('Romanian Deadlift', 'Lower Back', 'secondary'),
    ('Sumo Deadlift', 'Glutes', 'primary'), ('Sumo Deadlift', 'Adductors', 'primary'), ('Sumo Deadlift', 'Hamstrings', 'primary'),
    ('Sumo Deadlift', 'Quads', 'secondary'), ('Sumo Deadlift', 'Lower Back', 'secondary'), ('Sumo Deadlift', 'Traps', 'secondary'),
    ('Bulgarian Split Squat', 'Quads', 'primary'), ('Bulgarian Split Squat', 'Glutes', 'primary'), ('Bulgarian Split Squat', 'Hamstrings', 'secondary'),
    ('Walking Lunge', 'Quads', 'primary'), ('Walking Lunge', 'Glutes', 'primary'), ('Walking Lunge', 'Hamstrings', 'secondary'),
    ('Goblet Squat', 'Quads', 'primary'), ('Goblet Squat', 'Glutes', 'secondary'), ('Goblet Squat', 'Abs', 'secondary'),
    ('Hip Thrust', 'Glutes', 'primary'), ('Hip Thrust', 'Hamstrings', 'secondary'),
    ('Leg Press', 'Quads', 'primary'), ('Leg Press', 'Glutes', 'secondary'),
    ('Hack Squat', 'Quads', 'primary'), ('Hack Squat', 'Glutes', 'secondary'),
    ('Smith Machine Squat', 'Quads', 'primary'), ('Smith Machine Squat', 'Glutes', 'secondary'),
    ('Leg Extension', 'Quads', 'primary'),
    ('Lying Leg Curl', 'Hamstrings', 'primary'),
    ('Seated Leg Curl', 'Hamstrings', 'primary'),
    ('Standing Calf Raise', 'Calves', 'primary'),
    ('Seated Calf Raise', 'Calves', 'primary'),
    ('Hip Adduction Machine', 'Adductors', 'primary'),
    ('Hip Abduction Machine', 'Abductors', 'primary'), ('Hip Abduction Machine', 'Glutes', 'secondary'),
    ('Bodyweight Squat', 'Quads', 'primary'), ('Bodyweight Squat', 'Glutes', 'secondary'),
    ('Glute Bridge', 'Glutes', 'primary'), ('Glute Bridge', 'Hamstrings', 'secondary'),
    ('Pistol Squat', 'Quads', 'primary'), ('Pistol Squat', 'Glutes', 'primary'),
    ('Nordic Curl', 'Hamstrings', 'primary');

INSERT INTO exercise_muscles (exercise_id, muscle_id, role)
SELECT e.exercise_id, m.muscle_id, map.role
FROM em_map map
JOIN exercises e ON e.name = map.exercise
JOIN muscles   m ON m.name = map.muscle;

DROP TEMPORARY TABLE em_map;
