# ReLoop marketplace and operations dashboard

This React frontend contains two sections in one local website:

- **Marketplace**: browse backend inventory by material category, search, inspect available items, build a trolley, and place inventory reservations.
- **Operations**: view backend sorting and inventory records, update inventory availability, and inspect machine, AI, and ESP32 status from the Edge Agent. Camera operations remain in the local Edge Agent.

The marketplace only displays stock returned by the backend. The current backend has no pricing, product listing, product condition, payment, or shipping API, so prices are shown as **Price on request**, condition as **Not graded**, and checkout creates order reservations only. Orders reserve individual inventory items using the existing `POST /orders` endpoint. The operations view does not send motion commands to the machine.

## Requirements

- Node.js 20.19+ or 22.12+
- Python environment with the existing backend and Edge Agent dependencies installed
- The backend at `127.0.0.1:8000` for inventory, categories, sorting records, and orders
- The Edge Agent at `127.0.0.1:8765` for machine, AI, and ESP32 status during local development

## Run locally

Start the existing FastAPI backend from the repository root:

```bash
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Start the existing Edge Agent in a second terminal from the repository root:

```bash
python -m pip install -r edge/agent/requirements.txt
python -m edge.agent.main
```

Install and start the frontend in a third terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the local URL printed by Vite (normally `http://127.0.0.1:5173`). The development server proxies `/api` to the backend and `/edge-agent` to the Edge Agent.

To create and serve the production build locally:

```bash
cd frontend
npm run build
npm run preview
```

The preview server listens on `127.0.0.1:4173` and uses the same local API proxies.

## Existing API integration

The frontend uses only routes already present in the repository:

- Backend: `GET /health`, `/categories`, `/sorting-events`, `/inventory`, `/inventory/{item_id}`, `PATCH /inventory/{item_id}`, `POST /orders`, and `GET /orders`.
- Edge Agent: `GET /api/status` for AI and machine information.

Start the backend and Edge Agent separately for local development. If either is offline, the UI shows a service status/error state and can be retried from the refresh control. Production Edge Agent polling requires `VITE_EDGE_AGENT_BASE_URL` at build time.
