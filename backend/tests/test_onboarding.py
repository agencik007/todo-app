"""
Tests for the first-login onboarding endpoint.
"""

from fastapi.testclient import TestClient

from models.category import Category


def _category_names(client: TestClient) -> set[str]:
    return {g["name"] for g in client.get("/categories").json()}


class TestOnboarding:
    def test_new_user_is_not_onboarded(self, authenticated_client: TestClient):
        response = authenticated_client.get("/auth/me")
        assert response.status_code == 200
        assert response.json()["onboardingCompleted"] is False

    def test_onboarding_creates_categories_in_user_language(
        self, authenticated_client: TestClient, test_db, test_user
    ):
        test_user.language = "pl"
        test_db.commit()

        response = authenticated_client.post(
            "/users/me/onboarding", json={"categoryKeys": ["HOME", "HEALTH"]}
        )
        assert response.status_code == 200
        assert response.json()["onboardingCompleted"] is True

        categories = authenticated_client.get("/categories").json()
        assert {g["name"] for g in categories} == {"Dom", "Zdrowie"}
        assert {g["color"] for g in categories} == {"blue", "red"}

    def test_onboarding_appends_after_existing_categories_in_catalog_order(
        self, authenticated_client: TestClient, test_db, test_user
    ):
        test_user.language = "pl"
        test_db.commit()
        authenticated_client.post("/categories", json={"name": "Moja"})

        authenticated_client.post(
            "/users/me/onboarding", json={"categoryKeys": ["HOME", "HEALTH"]}
        )

        categories = authenticated_client.get("/categories").json()
        assert [(c["name"], c["index"]) for c in categories] == [
            ("Moja", 0),
            ("Dom", 1),
            ("Zdrowie", 2),
        ]

    def test_onboarding_skip_with_empty_list(self, authenticated_client: TestClient):
        response = authenticated_client.post(
            "/users/me/onboarding", json={"categoryKeys": []}
        )
        assert response.status_code == 200
        assert response.json()["onboardingCompleted"] is True
        assert authenticated_client.get("/categories").json() == []

    def test_onboarding_skips_existing_names_case_insensitive(
        self, authenticated_client: TestClient, test_db, test_user
    ):
        test_db.add(Category(name="dom", color="blue", user_id=test_user.id))
        test_db.commit()
        test_user.language = "pl"
        test_db.commit()

        response = authenticated_client.post(
            "/users/me/onboarding", json={"categoryKeys": ["HOME"]}
        )
        assert response.status_code == 200
        names = [g["name"] for g in authenticated_client.get("/categories").json()]
        assert names == ["dom"]

    def test_onboarding_respects_category_limit(
        self, authenticated_client: TestClient, test_db, test_user
    ):
        test_db.add_all(
            Category(name=f"Existing {i}", color="blue", user_id=test_user.id)
            for i in range(49)
        )
        test_db.commit()

        response = authenticated_client.post(
            "/users/me/onboarding", json={"categoryKeys": ["HOME", "WORK"]}
        )
        assert response.status_code == 200
        assert len(authenticated_client.get("/categories").json()) == 50

    def test_onboarding_unknown_key_returns_422(self, authenticated_client: TestClient):
        response = authenticated_client.post(
            "/users/me/onboarding", json={"categoryKeys": ["NOPE"]}
        )
        assert response.status_code == 422

    def test_onboarding_repeat_returns_409(self, authenticated_client: TestClient):
        first = authenticated_client.post(
            "/users/me/onboarding", json={"categoryKeys": ["HOME"]}
        )
        assert first.status_code == 200
        second = authenticated_client.post(
            "/users/me/onboarding", json={"categoryKeys": ["WORK"]}
        )
        assert second.status_code == 409
        assert "USER_ONBOARDING_ALREADY_COMPLETED" in str(second.json()["detail"])

    def test_onboarding_requires_auth(self, client: TestClient):
        response = client.post("/users/me/onboarding", json={"categoryKeys": []})
        assert response.status_code == 401


def test_duplicate_names_still_count_toward_limit(
    authenticated_client, test_db, test_user
):
    test_db.add_all(Category(name="Same", user_id=test_user.id) for _ in range(50))
    test_db.commit()
    response = authenticated_client.post(
        "/users/me/onboarding", json={"categoryKeys": ["HOME"]}
    )
    assert response.status_code == 200
    assert len(authenticated_client.get("/categories").json()) == 50
