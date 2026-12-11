"""Regression coverage for account separation and concurrent draft edits."""


def test_private_research_draft_rejects_stale_writes(department_client):
    client, headers = department_client
    path = "/api/v1/research/draft"
    owner = headers["member"]
    other = headers["submitter"]
    foreign = headers["other"]
    document = {"question": "Public research question", "sources": [], "evidence": [], "findings": []}

    assert client.get(path).status_code == 401
    assert client.get(path, headers=owner).json() == {"revision": 0, "document": None}
    assert client.put(path, headers=owner, json={"revision": 0, "document": document}).json() == {
        "revision": 1,
    }
    assert client.get(path, headers=owner).json() == {"revision": 1, "document": document}
    for viewer in (other, foreign):
        assert client.get(path, headers=viewer).json() == {"revision": 0, "document": None}
        assert client.put(path, headers=viewer, json={"revision": 1, "document": document}).status_code == 409
    assert client.put(path, headers=owner, json={"revision": 0, "document": document}).status_code == 409
    assert client.put(path, headers=owner, json={"revision": 1, "document": document}).json() == {
        "revision": 2,
    }
    assert client.put(path, headers=owner, json={"revision": 1, "document": document}).status_code == 409

    document["findings"] = [{"evidence": 0, "note": "Missing evidence"}]
    assert client.put(path, headers=owner, json={"revision": 2, "document": document}).status_code == 422
