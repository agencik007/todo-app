"""
LEGACY-GROUPS: what a frontend released before the rename still sends and reads.

Its service worker keeps it running until the page is reloaded, and changes it
queued offline are sent with the old names. Delete this file together with the
aliases, one release after the rename.
"""

from fastapi.testclient import TestClient

from main import app


class TestLegacyGroupsApi:
    def test_groups_path_serves_categories(
        self, authenticated_client: TestClient, sample_category
    ):
        response = authenticated_client.get("/groups")

        assert response.status_code == 200
        assert [c["id"] for c in response.json()] == [sample_category.id]

    def test_groups_path_creates_updates_and_deletes(
        self, authenticated_client: TestClient
    ):
        created = authenticated_client.post("/groups", json={"name": "Old client"})
        assert created.status_code == 201
        category_id = created.json()["id"]

        updated = authenticated_client.put(
            f"/groups/{category_id}", json={"name": "Renamed"}
        )
        assert updated.json()["name"] == "Renamed"

        assert authenticated_client.delete(f"/groups/{category_id}").status_code == 200
        assert authenticated_client.get("/categories").json() == []

    def test_groups_catalog(self, authenticated_client: TestClient):
        legacy = authenticated_client.get("/groups/catalog")

        assert legacy.status_code == 200
        assert legacy.json() == authenticated_client.get("/categories/catalog").json()

    def test_create_todo_with_group_id(
        self, authenticated_client: TestClient, sample_category
    ):
        response = authenticated_client.post(
            "/todos", json={"title": "Queued offline", "groupId": sample_category.id}
        )

        assert response.status_code == 201
        body = response.json()
        assert body["categoryId"] == sample_category.id
        assert body["groupId"] == sample_category.id
        assert body["category"]["name"] == sample_category.name
        assert body["group"] == body["category"]

    def test_update_todo_with_group_id_and_clear_it(
        self, authenticated_client: TestClient, sample_category
    ):
        todo_id = authenticated_client.post("/todos", json={"title": "Move me"}).json()[
            "id"
        ]

        moved = authenticated_client.put(
            f"/todos/{todo_id}", json={"groupId": sample_category.id}
        )
        assert moved.json()["categoryId"] == sample_category.id

        cleared = authenticated_client.put(f"/todos/{todo_id}", json={"groupId": None})
        assert cleared.json()["categoryId"] is None

    def test_an_update_without_either_name_keeps_the_category(
        self, authenticated_client: TestClient, sample_category
    ):
        todo_id = authenticated_client.post(
            "/todos", json={"title": "Keep", "categoryId": sample_category.id}
        ).json()["id"]

        response = authenticated_client.put(f"/todos/{todo_id}", json={"title": "Kept"})

        assert response.json()["categoryId"] == sample_category.id

    def test_filter_todos_by_group_id(
        self, authenticated_client: TestClient, sample_category
    ):
        authenticated_client.post(
            "/todos", json={"title": "In", "categoryId": sample_category.id}
        )
        authenticated_client.post("/todos", json={"title": "Out"})

        response = authenticated_client.get(f"/todos?groupId={sample_category.id}")

        assert [t["title"] for t in response.json()] == ["In"]

    def test_suggest_group_path(
        self, authenticated_client: TestClient, sample_category
    ):
        response = authenticated_client.post(
            "/todos/suggest-group", json={"title": sample_category.name}
        )

        assert response.status_code == 200
        body = response.json()
        assert body["groupId"] == body["categoryId"]
        assert body["newGroup"] == body["newCategory"]

    def test_onboarding_with_group_keys(self, authenticated_client: TestClient):
        response = authenticated_client.post(
            "/users/me/onboarding", json={"groupKeys": ["HOME"]}
        )

        assert response.status_code == 200
        assert len(authenticated_client.get("/categories").json()) == 1

    def test_legacy_names_stay_out_of_the_schema(self):
        # Not /openapi.json: it is only served with DEBUG on.
        schema = app.openapi()

        assert not [p for p in schema["paths"] if "group" in p]
        schemas = schema["components"]["schemas"]
        for name in ("Todo", "TodoCreate", "TodoUpdate", "OnboardingRequest"):
            properties = [
                key
                for schema_name, model in schemas.items()
                if schema_name.split("-")[0] == name
                for key in model["properties"]
            ]
            assert properties, name
            assert not [p for p in properties if "group" in p.lower()], name
