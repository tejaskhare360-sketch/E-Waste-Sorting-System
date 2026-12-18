from sqlalchemy import inspect, select

from backend.app.constants import WASTE_CATEGORIES
from backend.app.models import WasteCategory


def test_startup_creates_tables_and_seeds_categories(app):
    from fastapi.testclient import TestClient

    with TestClient(app) as client:
        table_names = set(inspect(app.state.engine).get_table_names())
        assert {
            "waste_categories",
            "sorted_items",
            "inventory",
            "orders",
        }.issubset(table_names)
        assert len(client.get("/categories").json()) == len(WASTE_CATEGORIES)

    # Startup can run again without duplicating the category seed rows.
    with TestClient(app) as client:
        assert [row["name"] for row in client.get("/categories").json()] == list(
            WASTE_CATEGORIES
        )


def test_database_enforces_unique_category_names(client, app):
    from sqlalchemy.exc import IntegrityError

    with app.state.session_factory() as session:
        session.add(WasteCategory(name="PCBs"))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
        else:
            raise AssertionError("duplicate category names must be rejected")

        names = list(session.scalars(select(WasteCategory.name)).all())
        assert len(names) == len(WASTE_CATEGORIES)
