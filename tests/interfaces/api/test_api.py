
import importlib
import sys
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

API_MODULE = "app.interfaces.api"


@pytest.fixture
def api():
    mock_client = MagicMock()
    mock_service = MagicMock()

    with (
        patch(
            "app.infrastructure.agent.llm_client.get_client",
            return_value=(mock_client, "TEST"),
        ),
        patch(
            "app.infrastructure.agent.llm_client.describe_mode",
            return_value="Test mode",
        ),
        patch(
            "app.application.screening.service.ScreeningService",
            return_value=mock_service,
        ),
    ):
        sys.modules.pop(API_MODULE, None)
        module = importlib.import_module(API_MODULE)

        yield module, mock_service

        sys.modules.pop(API_MODULE, None)


@pytest.fixture
def client(api):
    module, _ = api
    return TestClient(module.app)


# ---------------------------------------------------------
# Health endpoint
# ---------------------------------------------------------

def test_health_returns_status_and_mode(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "mode": "TEST",
    }


# ---------------------------------------------------------
# Payment screening
# ---------------------------------------------------------

def test_screen_success(client, api):
    _, service = api
    expected = {"case_id": "CASE-001", "status": "PENDING_REVIEW"}
    service.submit_payment.return_value = expected

    response = client.post(
        "/screen",
        json={
            "payment_id": "PAY-001",
            "amount": 1000,
            "currency": "USD",
            "parties": [
                {
                    "role": "SENDER",
                    "name": "HIZBALLAH",
                    "country": "Lebanon",
                    "type": "entity",
                }
            ],
        },
    )

    assert response.status_code == 200
    assert response.json() == expected
    service.submit_payment.assert_called_once()


def test_screen_converts_parties_to_dicts(client, api):
    _, service = api
    service.submit_payment.return_value = {"case_id": "CASE-002"}

    response = client.post(
        "/screen",
        json={
            "payment_id": "PAY-002",
            "amount": 500,
            "parties": [
                {"name": "John Smith"}
            ],
        },
    )

    assert response.status_code == 200

    submitted_data = service.submit_payment.call_args.args[0]

    assert isinstance(submitted_data["parties"][0], dict)
    assert submitted_data["parties"][0]["name"] == "John Smith"
    assert submitted_data["parties"][0]["role"] == "party"
    assert submitted_data["parties"][0]["type"] == "individual"


def test_screen_validation_error_returns_400(client, api):
    _, service = api
    service.submit_payment.side_effect = ValueError(
        "Invalid payment"
    )

    response = client.post(
        "/screen",
        json={
            "payment_id": "PAY-003",
            "amount": 100,
            "parties": [{"name": "John Smith"}],
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid payment"


def test_invalid_payment_returns_422(client):
    response = client.post(
        "/screen",
        json={
            "amount": 100,
            "parties": [],
        },
    )

    assert response.status_code == 422


# ---------------------------------------------------------
# Case listing
# ---------------------------------------------------------

def test_list_cases_without_status(client, api):
    _, service = api
    expected = [{"case_id": "CASE-001"}]
    service.list_cases.return_value = expected

    response = client.get("/cases")

    assert response.status_code == 200
    assert response.json() == expected
    service.list_cases.assert_called_once_with(None)


def test_list_cases_with_status(client, api):
    _, service = api
    service.list_cases.return_value = []

    response = client.get("/cases?status=PENDING_REVIEW")

    assert response.status_code == 200
    service.list_cases.assert_called_once_with("PENDING_REVIEW")


def test_list_cases_invalid_status_returns_422(client):
    response = client.get("/cases?status=INVALID_STATUS")

    assert response.status_code == 422


# ---------------------------------------------------------
# Get case
# ---------------------------------------------------------

def test_get_case_success(client, api):
    _, service = api
    expected = {"case_id": "CASE-001", "status": "PENDING_REVIEW"}
    service.get_case.return_value = expected

    response = client.get("/cases/CASE-001")

    assert response.status_code == 200
    assert response.json() == expected
    service.get_case.assert_called_once_with("CASE-001")


def test_get_case_not_found(client, api):
    _, service = api
    service.get_case.return_value = None

    response = client.get("/cases/UNKNOWN")

    assert response.status_code == 404
    assert response.json()["detail"] == "case not found"


# ---------------------------------------------------------
# Case review
# ---------------------------------------------------------

def test_review_case_success(client, api):
    _, service = api
    expected = {"case_id": "CASE-001", "status": "RELEASED"}
    service.review.return_value = expected

    response = client.post(
        "/cases/CASE-001/review",
        json={
            "action": "APPROVE",
            "reviewer": "alice",
            "reason": "Verified and approved",
        },
    )

    assert response.status_code == 200
    assert response.json() == expected

    args = service.review.call_args.args

    assert args[0] == "CASE-001"
    assert args[1].value == "APPROVE"
    assert args[2] == "alice"
    assert args[3] == "Verified and approved"


def test_review_case_not_found(client, api):
    _, service = api
    service.review.side_effect = KeyError("CASE-UNKNOWN")

    response = client.post(
        "/cases/CASE-UNKNOWN/review",
        json={
            "action": "APPROVE",
            "reviewer": "alice",
            "reason": "Approved",
        },
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "case not found"


def test_review_case_conflict(client, api):
    _, service = api
    service.review.side_effect = api[0].ReviewError(
        "Case already reviewed"
    )

    response = client.post(
        "/cases/CASE-001/review",
        json={
            "action": "APPROVE",
            "reviewer": "alice",
            "reason": "Approved",
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Case already reviewed"


def test_invalid_review_action_returns_422(client):
    response = client.post(
        "/cases/CASE-001/review",
        json={
            "action": "INVALID",
            "reviewer": "alice",
            "reason": "Test",
        },
    )

    assert response.status_code == 422


# ---------------------------------------------------------
# Audit endpoint
# ---------------------------------------------------------

def test_case_audit_success(client, api):
    _, service = api
    service.get_case.return_value = {"case_id": "CASE-001"}

    expected_audit = [
        {"event": "SCREENED"},
        {"event": "APPROVED"},
    ]
    service.audit.read_case.return_value = expected_audit

    response = client.get("/cases/CASE-001/audit")

    assert response.status_code == 200
    assert response.json() == expected_audit
    service.audit.read_case.assert_called_once_with("CASE-001")


def test_case_audit_not_found(client, api):
    _, service = api
    service.get_case.return_value = None

    response = client.get("/cases/UNKNOWN/audit")

    assert response.status_code == 404
    assert response.json()["detail"] == "case not found"
    service.audit.read_case.assert_not_called()
