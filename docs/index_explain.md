# MongoDB index explain results

## Pattern 1: one user's body metrics in a date range (trend chart)

Collection `body_metrics` has 900 documents. Index `user_date_unique`.

Filter `{'user_id': 2, 'date': {'$gte': datetime.datetime(2026, 9, 13, 0, 0), '$lte': datetime.datetime(2026, 12, 12, 0, 0)}}`, sort `{'date': 1}`

| Run | Plan stages | Returned | Keys examined | Docs examined | Time (ms) |
| --- | --- | --- | --- | --- | --- |
| No index | SORT > COLLSCAN | 75 | 0 | 900 | 1 |
| With index | FETCH > IXSCAN | 75 | 75 | 75 | 0 |

## Pattern 2: one user's 10 newest workout notes (notes history)

Collection `workout_notes` has 333 documents. Index `user_date_desc`.

Filter `{'user_id': 2}`, sort `{'date': -1}`, limit 10

| Run | Plan stages | Returned | Keys examined | Docs examined | Time (ms) |
| --- | --- | --- | --- | --- | --- |
| No index | SORT > COLLSCAN | 10 | 0 | 333 | 0 |
| With index | LIMIT > FETCH > IXSCAN | 10 | 10 | 10 | 0 |
