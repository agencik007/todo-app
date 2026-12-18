"""
Tests for Category API endpoints.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from models.category import Category
from models.schemas import CategoryCreate
from models.todo import Todo
from models.user import User
from routes.categories import create_category
from tests.conftest import TestingSessionLocal


class TestCategoryAPI:
    """Test the Category REST API endpoints."""

    # =============================================================================
    # GET /categories
    # =============================================================================

    def test_get_empty_categories(self, authenticated_client: TestClient):
        """Test GET /categories returns empty list when no categories exist."""
        response = authenticated_client.get("/categories")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 0

    def test_get_categories_after_create(
        self, authenticated_client: TestClient, sample_category
    ):
        """Test GET /categories returns created categories."""
        response = authenticated_client.get("/categories")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["name"] == sample_category.name
        assert data[0]["id"] == sample_category.id

    def test_get_categories_requires_auth(self, client: TestClient):
        """Test GET /categories requires authentication."""
        response = client.get("/categories")
        assert response.status_code == 401

    def test_get_categories_isolation_owner(
        self, authenticated_client: TestClient, sample_category
    ):
        """Test that owner can see their own category."""
        response = authenticated_client.get("/categories")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["id"] == sample_category.id

    def test_get_categories_isolation_other_user(
        self, second_authenticated_client: TestClient, sample_category
    ):
        """Test that another user cannot see the category."""
        response = second_authenticated_client.get("/categories")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 0

    # =============================================================================
    # GET /categories/{id}
    # =============================================================================

    def test_get_single_category(
        self, authenticated_client: TestClient, sample_category
    ):
        """Test GET /categories/{id} returns specific category."""
        response = authenticated_client.get(f"/categories/{sample_category.id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == sample_category.id
        assert data["name"] == sample_category.name

    def test_get_nonexistent_category(self, authenticated_client: TestClient):
        """Test GET /categories/{id} returns 404 for non-existent category."""
        response = authenticated_client.get("/categories/999")
        assert response.status_code == 404
        assert response.json()["detail"]["messageCode"] == "CATEGORY_NOT_FOUND"

    def test_get_category_no_access(
        self, second_authenticated_client: TestClient, sample_category
    ):
        """Test GET /categories/{id} returns 404 for someone else's category."""
        # Returns 404, not 403 - same as a non-existent category, so the
        # response can't be used to enumerate other users' category IDs.
        response = second_authenticated_client.get(f"/categories/{sample_category.id}")
        assert response.status_code == 404
        assert response.json()["detail"]["messageCode"] == "CATEGORY_NOT_FOUND"

    # =============================================================================
    # POST /categories
    # =============================================================================

    def test_create_category(self, authenticated_client: TestClient):
        """Test POST /categories creates a new category."""
        category_data = {"name": "Work", "color": "red"}
        response = authenticated_client.post("/categories", json=category_data)
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Work"
        assert data["color"] == "red"
        assert "id" in data

    def test_create_category_default_color(self, authenticated_client: TestClient):
        """Test POST /categories uses default color if not specified."""
        category_data = {"name": "Default Color"}
        response = authenticated_client.post("/categories", json=category_data)
        assert response.status_code == 201
        data = response.json()
        assert data["color"] == "blue"  # Default in model/schema

    def test_create_category_validation_error(self, authenticated_client: TestClient):
        """Test POST /categories rejects invalid data."""
        # Missing name
        response = authenticated_client.post("/categories", json={})
        assert response.status_code == 422

        # Empty name
        response = authenticated_client.post("/categories", json={"name": ""})
        assert response.status_code == 422

    def test_create_category_invalid_color(self, authenticated_client: TestClient):
        """Test POST /categories rejects invalid color."""
        response = authenticated_client.post(
            "/categories", json={"name": "Test", "color": "invalid"}
        )
        assert response.status_code == 422

    def test_create_category_name_too_long(self, authenticated_client: TestClient):
        """Test POST /categories rejects name longer than 50 chars."""
        response = authenticated_client.post("/categories", json={"name": "a" * 51})
        assert response.status_code == 422

    def test_create_category_limit(
        self, authenticated_client: TestClient, test_db, test_user
    ):
        """Test POST /categories enforces the limit of 50 categories."""
        # Pre-fill 50 categories
        for i in range(50):
            g = Category(name=f"Category {i}", user_id=test_user.id)
            test_db.add(g)
        test_db.commit()

        # Try to create 51st category
        response = authenticated_client.post("/categories", json={"name": "Over Limit"})
        assert response.status_code == 400
        assert response.json()["detail"]["messageCode"] == "CATEGORY_LIMIT_REACHED"

    def test_create_category_requires_auth(self, client: TestClient):
        """Test POST /categories requires authentication."""
        response = client.post("/categories", json={"name": "No Auth"})
        assert response.status_code == 401

    # =============================================================================
    # PUT /categories/{id}
    # =============================================================================

    def test_update_category(self, authenticated_client: TestClient, sample_category):
        """Test PUT /categories/{id} updates existing category."""
        update_data = {"name": "Updated Name", "color": "green"}
        response = authenticated_client.put(
            f"/categories/{sample_category.id}", json=update_data
        )
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Updated Name"
        assert data["color"] == "green"

    def test_partial_update_category_name(
        self, authenticated_client: TestClient, sample_category
    ):
        """Test PUT /categories/{id} allows partial update of name."""
        update_data = {"name": "Name Only"}
        response = authenticated_client.put(
            f"/categories/{sample_category.id}", json=update_data
        )
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Name Only"
        assert data["color"] == sample_category.color.value

    def test_partial_update_category_color(
        self, authenticated_client: TestClient, sample_category
    ):
        """Test PUT /categories/{id} allows partial update of color."""
        update_data = {"color": "pink"}
        response = authenticated_client.put(
            f"/categories/{sample_category.id}", json=update_data
        )
        assert response.status_code == 200
        data = response.json()
        assert data["color"] == "pink"
        assert data["name"] == sample_category.name

    def test_update_nonexistent_category(self, authenticated_client: TestClient):
        """Test PUT /categories/{id} returns 404 for non-existent category."""
        response = authenticated_client.put("/categories/999", json={"name": "Ghost"})
        assert response.status_code == 404

    def test_update_category_no_permission(
        self, second_authenticated_client: TestClient, sample_category
    ):
        """Test PUT /categories/{id} returns 404 for someone else's category."""
        # Returns 404, not 403 - same as a non-existent category, so the
        # response can't be used to enumerate other users' category IDs.
        response = second_authenticated_client.put(
            f"/categories/{sample_category.id}", json={"name": "Steal"}
        )
        assert response.status_code == 404
        assert response.json()["detail"]["messageCode"] == "CATEGORY_NOT_FOUND"

    # =============================================================================
    # DELETE /categories/{id}
    # =============================================================================

    def test_delete_category(self, authenticated_client: TestClient, sample_category):
        """Test DELETE /categories/{id} deletes existing category."""
        response = authenticated_client.delete(f"/categories/{sample_category.id}")
        assert response.status_code == 200
        assert response.json()["message"] == "CATEGORY_DELETED_SUCCESS"

        # Verify it's gone
        get_response = authenticated_client.get(f"/categories/{sample_category.id}")
        assert get_response.status_code == 404

    def test_delete_nonexistent_category(self, authenticated_client: TestClient):
        """Test DELETE /categories/{id} returns 404 for non-existent category."""
        response = authenticated_client.delete("/categories/999")
        assert response.status_code == 404

    def test_delete_category_no_permission(
        self, second_authenticated_client: TestClient, sample_category
    ):
        """Test DELETE /categories/{id} returns 404 for someone else's category."""
        # Returns 404, not 403 - same as a non-existent category, so the
        # response can't be used to enumerate other users' category IDs.
        response = second_authenticated_client.delete(
            f"/categories/{sample_category.id}"
        )
        assert response.status_code == 404
        assert response.json()["detail"]["messageCode"] == "CATEGORY_NOT_FOUND"

    def test_delete_category_unlinks_todos(
        self, authenticated_client: TestClient, test_db, test_user, sample_category
    ):
        """Test that deleting a category sets category_id to null in its todos."""
        # Create a todo in this category
        todo = Todo(
            title="Grouped Todo", user_id=test_user.id, category_id=sample_category.id
        )
        test_db.add(todo)
        test_db.commit()

        # Delete the category
        authenticated_client.delete(f"/categories/{sample_category.id}")

        # Verify todo still exists but category_id is None
        test_db.refresh(todo)
        assert todo.category_id is None

    # =============================================================================
    # Order: GET /categories and PATCH /categories/{id}/reorder
    # =============================================================================

    @staticmethod
    def _create(client: TestClient, *names: str) -> list[int]:
        return [
            client.post("/categories", json={"name": name}).json()["id"]
            for name in names
        ]

    @staticmethod
    def _order(response) -> list[tuple[str, int]]:
        assert response.status_code == 200
        return [(category["name"], category["index"]) for category in response.json()]

    def test_new_categories_go_to_the_bottom(self, authenticated_client: TestClient):
        self._create(authenticated_client, "A", "B", "C")

        order = self._order(authenticated_client.get("/categories"))

        assert order == [("A", 0), ("B", 1), ("C", 2)]

    @pytest.mark.parametrize(
        ("moved", "position", "expected"),
        [
            (0, 2, ["B", "C", "A"]),
            (2, 0, ["C", "A", "B"]),
            (1, 1, ["A", "B", "C"]),
            (0, 99, ["B", "C", "A"]),
        ],
    )
    def test_reorder_moves_category_and_renumbers(
        self, authenticated_client: TestClient, moved, position, expected
    ):
        ids = self._create(authenticated_client, "A", "B", "C")

        response = authenticated_client.patch(
            f"/categories/{ids[moved]}/reorder", json={"index": position}
        )

        wanted = [(name, index) for index, name in enumerate(expected)]
        assert self._order(response) == wanted
        assert self._order(authenticated_client.get("/categories")) == wanted

    def test_reorder_index_is_a_position_even_after_a_delete(
        self, authenticated_client: TestClient
    ):
        ids = self._create(authenticated_client, "A", "B", "C")
        authenticated_client.delete(f"/categories/{ids[1]}")

        response = authenticated_client.patch(
            f"/categories/{ids[2]}/reorder", json={"index": 0}
        )

        assert self._order(response) == [("C", 0), ("A", 1)]

    @pytest.mark.parametrize("body", [{}, {"index": -1}, {"index": "x"}])
    def test_reorder_rejects_bad_index(
        self, authenticated_client: TestClient, sample_category, body
    ):
        response = authenticated_client.patch(
            f"/categories/{sample_category.id}/reorder", json=body
        )

        assert response.status_code == 422

    def test_reorder_other_users_category_is_not_found(
        self, second_authenticated_client: TestClient, sample_category
    ):
        response = second_authenticated_client.patch(
            f"/categories/{sample_category.id}/reorder", json={"index": 0}
        )

        assert response.status_code == 404
        assert response.json()["detail"]["messageCode"] == "CATEGORY_NOT_FOUND"

    def test_reorder_requires_auth(self, client: TestClient):
        response = client.patch("/categories/1/reorder", json={"index": 0})

        assert response.status_code == 401


def test_null_category_fields_are_rejected(authenticated_client):
    client = authenticated_client
    category = client.post("/categories", json={"name": "Home"}).json()
    for field in ("name", "color"):
        assert (
            client.put(f"/categories/{category['id']}", json={field: None}).status_code
            == 422
        )
    assert client.get("/categories").json() == [category]


def test_concurrent_creates_share_last_slot(test_db, test_user):
    uid = test_user.id
    test_db.add_all(Category(name=str(i), user_id=uid, index=i) for i in range(49))
    test_db.commit()
    ready = Barrier(2, timeout=10)

    def create(name):
        with TestingSessionLocal() as db:
            user = db.get(User, uid)
            ready.wait()
            try:
                create_category(CategoryCreate(name=name), db, user, None)
            except HTTPException as error:
                return error.status_code
            return 201

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(create, ["A", "B"])) == [201, 400]
    assert test_db.query(Category).filter_by(user_id=uid).count() == 50
