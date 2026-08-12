import httpx

from app.config import settings


class AdvantageClient:
    def __init__(
        self,
        base_url: str | None = None,
        token: str | None = None,
        path: str | None = None,
        timeout: float | None = None,
    ):
        self.base_url = (base_url or settings.advantage_base_url).rstrip("/")
        self.path = path or settings.advantage_click_path
        self.url = f"{self.base_url}{self.path}"
        self.token = token or settings.advantage_token
        self.timeout = timeout or settings.http_timeout_seconds

    def send(self, payload: dict) -> tuple[bool, int | None, str]:
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }

        try:
            response = httpx.post(
                self.url,
                json=payload,
                headers=headers,
                timeout=self.timeout,
            )

            success = response.status_code == 200

            return success, response.status_code, response.text

        except httpx.HTTPError as exc:
            return False, None, str(exc)