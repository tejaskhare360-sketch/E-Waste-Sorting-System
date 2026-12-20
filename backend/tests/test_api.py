from uuid import uuid4


def _create_successful_event(client) -> dict:
    response = client.post(
        "/sorting-events",
        json={
            "category": "PCBs",
            "ai_confidence": 0.91,
            "sorting_status": "success",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_health_and_seeded_categories(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "database": "ok"}

    categories = client.get("/categories")
    assert categories.status_code == 200
    assert [category["name"] for category in categories.json()] == [
        "PCBs",
        "Wires",
        "Cells and Batteries",
        "Plastic Scrap",
        "Scrap Metals",
        "Others",
    ]
    assert [category["bin_index"] for category in categories.json()] == list(range(6))


def test_successful_sorting_event_creates_inventory(client):
    event = _create_successful_event(client)
    assert event["category"] == "PCBs"
    assert event["ai_confidence"] == 0.91
    assert event["sorting_status"] == "success"
    assert event["item_id"]
    assert event["timestamp"].endswith("Z")

    events = client.get("/sorting-events").json()
    assert len(events) == 1
    assert events[0]["item_id"] == event["item_id"]

    inventory = client.get("/inventory").json()
    assert len(inventory) == 1
    assert inventory[0]["item_id"] == event["item_id"]
    assert inventory[0]["availability"] == "available"
    assert inventory[0]["category"] == "PCBs"

    detail = client.get(f"/inventory/{event['item_id']}")
    assert detail.status_code == 200
    assert detail.json() == inventory[0]


def test_review_and_failed_events_do_not_create_inventory(client):
    for category, status in (("Others", "needs_review"), ("Wires", "failed")):
        response = client.post(
            "/sorting-events",
            json={
                "category": category,
                "ai_confidence": 0.2,
                "sorting_status": status,
            },
        )
        assert response.status_code == 201

    assert len(client.get("/sorting-events").json()) == 2
    assert client.get("/inventory").json() == []


def test_sorting_event_validation_and_duplicate_item_conflict(client):
    invalid_payloads = [
        {
            "category": "Unknown",
            "ai_confidence": 0.9,
            "sorting_status": "success",
        },
        {"category": "PCBs", "ai_confidence": 1.01, "sorting_status": "success"},
        {"category": "Others", "ai_confidence": 0.2, "sorting_status": "success"},
        {
            "category": "PCBs",
            "ai_confidence": 0.9,
            "sorting_status": "success",
            "timestamp": "2025-01-02T03:04:05",
        },
    ]
    for payload in invalid_payloads:
        assert client.post("/sorting-events", json=payload).status_code == 422

    item_id = str(uuid4())
    payload = {
        "item_id": item_id,
        "category": "Wires",
        "ai_confidence": 0.9,
        "sorting_status": "success",
    }
    assert client.post("/sorting-events", json=payload).status_code == 201
    duplicate = client.post("/sorting-events", json=payload)
    assert duplicate.status_code == 409
    assert "conflicts" in duplicate.json()["detail"]


def test_inventory_patch_and_order_reservation(client):
    event = _create_successful_event(client)
    item_id = event["item_id"]

    patched = client.patch(
        f"/inventory/{item_id}", json={"availability": "reserved"}
    )
    assert patched.status_code == 200
    assert patched.json()["availability"] == "reserved"

    restored = client.patch(
        f"/inventory/{item_id}", json={"availability": "available"}
    )
    assert restored.status_code == 200

    order = client.post("/orders", json={"item_id": item_id})
    assert order.status_code == 201
    assert order.json()["item_id"] == item_id
    assert order.json()["status"] == "placed"
    assert client.get(f"/inventory/{item_id}").json()["availability"] == "reserved"

    orders = client.get("/orders")
    assert orders.status_code == 200
    assert len(orders.json()) == 1
    assert orders.json()[0]["order_id"] == order.json()["order_id"]

    unavailable = client.post("/orders", json={"item_id": item_id})
    assert unavailable.status_code == 409


def test_missing_inventory_and_order_items_return_404(client):
    missing_id = str(uuid4())
    assert client.get(f"/inventory/{missing_id}").status_code == 404
    assert client.patch(
        f"/inventory/{missing_id}", json={"availability": "sold"}
    ).status_code == 404
    assert client.post("/orders", json={"item_id": missing_id}).status_code == 404


def test_pagination_and_filters(client):
    first = _create_successful_event(client)
    _create_successful_event(client)
    client.patch(
        f"/inventory/{first['item_id']}", json={"availability": "sold"}
    )

    assert len(client.get("/sorting-events", params={"limit": 1}).json()) == 1
    assert len(client.get("/sorting-events", params={"offset": 1}).json()) == 1
    available = client.get("/inventory", params={"availability": "available"})
    assert len(available.json()) == 1
    invalid_page = client.get("/inventory", params={"limit": 0})
    assert invalid_page.status_code == 422
