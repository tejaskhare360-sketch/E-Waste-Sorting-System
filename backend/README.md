# E-Waste Sorting API

This FastAPI service stores category, sorting-event, inventory, and order
records in SQLite. It does not connect to the camera, classifier, serial
controller, or ESP32; clients must send sorting events explicitly.

## Setup and run

From the repository root, create and activate a Python environment, install the
backend dependencies, and start the API:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload
```

The service creates `backend/ewaste.sqlite3` and its tables at startup, then
seeds the five trained categories plus the `Others` review fallback. Set
`EWASTE_DATABASE_URL` to use a different SQLAlchemy SQLite URL. Interactive API
documentation is available at `http://127.0.0.1:8000/docs`.

## API

- `GET /health` checks that the API can query its database.
- `GET /categories` lists the seeded categories.
- `POST /sorting-events` records an item ID (generated if omitted), category,
  AI confidence from `0` to `1`, status, and optional timezone-aware timestamp.
- `GET /sorting-events?limit=50&offset=0` returns recent events.
- `GET /inventory` lists inventory; optional `availability` filter accepts
  `available`, `reserved`, or `sold`.
- `GET /inventory/{item_id}` returns one inventory item.
- `PATCH /inventory/{item_id}` changes its `availability`.
- `POST /orders` reserves one available inventory item and returns an order.
- `GET /orders?limit=50&offset=0` lists orders.

Sorting statuses are `success`, `needs_review`, and `failed`. A `success` event
creates an available inventory record in the same database transaction.
`Others` events must be marked `needs_review` or `failed` and never create
inventory. Placing an order reserves the item; this minimum API has no order
cancellation or fulfillment endpoint yet.

Example sorting event:

```sh
curl -X POST http://127.0.0.1:8000/sorting-events \
  -H 'Content-Type: application/json' \
  -d '{"category":"PCBs","ai_confidence":0.91,"sorting_status":"success"}'
```

Example order:

```sh
curl -X POST http://127.0.0.1:8000/orders \
  -H 'Content-Type: application/json' \
  -d '{"item_id":"REPLACE_WITH_AVAILABLE_ITEM_UUID"}'
```

## Tests

Run the API and database tests from the repository root:

```sh
python -m pytest backend/tests -q
```

Tests use temporary SQLite databases and do not modify the runtime database.
