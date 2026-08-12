import httpx
import respx

from app.clients.advantage_client import AdvantageClient


class TestAdvantageClient:
    @respx.mock
    def test_send_success_returns_true(self):
        url = "https://test.advantage.com/api/v3/click/"

        respx.post(url).mock(
            return_value=httpx.Response(200, json={"status": "ok"})
        )

        client = AdvantageClient(
            base_url="https://test.advantage.com",
            token="test-token",
        )

        ok, status_code, details = client.send({"clid": "test"})

        assert ok is True
        assert status_code == 200

    @respx.mock
    def test_send_non_200_returns_false(self):
        url = "https://test.advantage.com/api/v3/click/"

        respx.post(url).mock(
            return_value=httpx.Response(500, text="Internal Server Error")
        )

        client = AdvantageClient(
            base_url="https://test.advantage.com",
            token="test-token",
        )

        ok, status_code, details = client.send({"clid": "test"})

        assert ok is False
        assert status_code == 500

    @respx.mock
    def test_send_401_unauthorized_returns_false(self):
        url = "https://test.advantage.com/api/v3/click/"

        respx.post(url).mock(
            return_value=httpx.Response(401, json={"detail": "Unauthorized"})
        )

        client = AdvantageClient(
            base_url="https://test.advantage.com",
            token="wrong-token",
        )

        ok, status_code, details = client.send({"clid": "test"})

        assert ok is False
        assert status_code == 401

    @respx.mock
    def test_send_network_error_returns_false(self):
        url = "https://test.advantage.com/api/v3/click/"

        respx.post(url).mock(side_effect=httpx.ConnectError("Connection refused"))

        client = AdvantageClient(
            base_url="https://test.advantage.com",
            token="test-token",
        )

        ok, status_code, details = client.send({"clid": "test"})

        assert ok is False
        assert status_code is None
        assert "Connection refused" in details

    @respx.mock
    def test_send_includes_auth_header(self):
        url = "https://test.advantage.com/api/v3/click/"

        route = respx.post(url).mock(
            return_value=httpx.Response(200, json={"status": "ok"})
        )

        client = AdvantageClient(
            base_url="https://test.advantage.com",
            token="my-secret-token",
        )

        client.send({"clid": "test"})

        assert route.called
        request = route.calls.last.request
        assert request.headers["Authorization"] == "Bearer my-secret-token"
        assert request.headers["Content-Type"] == "application/json"