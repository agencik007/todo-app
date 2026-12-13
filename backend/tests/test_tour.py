"""
Tests for the guided tour completion endpoint.
"""

from fastapi.testclient import TestClient

from models.user import User


class TestTour:
    def test_new_user_has_not_finished_the_tour(self, authenticated_client: TestClient):
        response = authenticated_client.get("/auth/me")
        assert response.status_code == 200
        assert response.json()["tourCompleted"] is False

    def test_complete_tour_sets_flag(
        self, authenticated_client: TestClient, test_db, test_user
    ):
        response = authenticated_client.post("/users/me/tour")
        assert response.status_code == 200
        assert response.json()["tourCompleted"] is True

        test_db.expire_all()
        assert test_db.get(User, test_user.id).tour_completed is True

    def test_complete_tour_is_idempotent_and_keeps_first_timestamp(
        self, authenticated_client: TestClient, test_db, test_user
    ):
        first = authenticated_client.post("/users/me/tour")
        assert first.status_code == 200
        test_db.expire_all()
        first_at = test_db.get(User, test_user.id).tour_completed_at
        assert first_at is not None

        second = authenticated_client.post("/users/me/tour")
        assert second.status_code == 200
        assert second.json()["tourCompleted"] is True
        test_db.expire_all()
        assert test_db.get(User, test_user.id).tour_completed_at == first_at

    def test_complete_tour_requires_auth(self, client: TestClient):
        response = client.post("/users/me/tour")
        assert response.status_code == 401
