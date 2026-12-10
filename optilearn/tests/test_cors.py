"""Other websites must not be able to read OptiLearn's API from a student's browser."""


def test_api_sends_no_cross_origin_permission(api_client):
    r = api_client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_preflight_from_another_site_is_not_allowed(api_client):
    r = api_client.options("/api/settings/network-mode", headers={
        "Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers
