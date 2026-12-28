"""Tests for /docs and /openapi.json."""
def test_docs_endpoint(client):
    response = client.get("/docs")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "swagger" in response.text.lower()


def test_openapi_json(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["info"]["title"] == "Cypher-AI"
    assert schema["info"]["version"] == "1.0.0"
    paths = schema["paths"]
    assert "/health" in paths
    assert "/api/v1/info" in paths
    assert "/api/v1/health" in paths
