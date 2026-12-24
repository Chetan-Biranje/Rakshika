import pytest

from universal_os.automation.validator import WorkflowValidationError, validate_workflow
from universal_os.main import create_app
from fastapi.testclient import TestClient


@pytest.mark.parametrize("definition", [
    {"nodes": [{"id": "a", "type": []}]},
    {"nodes": [{"id": "a", "type": "trigger.manual"}], "edges": [{"from": [], "to": "a"}]},
])
def test_invalid_graph_types_are_rejected(definition):
    with pytest.raises(WorkflowValidationError):
        validate_workflow(definition)


def test_api_errors_are_not_cacheable():
    response = TestClient(create_app()).get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.headers["cache-control"] == "no-store"
