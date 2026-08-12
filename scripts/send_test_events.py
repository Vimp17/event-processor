import os
import time

import httpx


API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
MOCK_BASE_URL = os.getenv("MOCK_BASE_URL", "http://localhost:9000")


def send_payment(clid: str, payout: float, ts: str) -> None:
    payload = {
        "clid": clid,
        "payout": payout,
        "ts": ts,
    }

    response = httpx.post(
        f"{API_BASE_URL}/events/payment",
        json=payload,
        timeout=10,
    )

    print("SEND PAYMENT")
    print(response.status_code)
    print(response.json())
    print()


def send_click(clid: str, ad_id: int, click_spend: float, ts: str) -> None:
    payload = {
        "clid": clid,
        "ad id": ad_id,
        "click spend": click_spend,
        "ts": ts,
    }

    response = httpx.post(
        f"{API_BASE_URL}/events/click",
        json=payload,
        timeout=10,
    )

    print("SEND CLICK")
    print(response.status_code)
    print(response.json())
    print()


def show_mock_events() -> None:
    response = httpx.get(
        f"{MOCK_BASE_URL}/mock/events",
        timeout=10,
    )

    print("MOCK ADVANTAGE EVENTS")
    print(response.status_code)
    print(response.json())
    print()


def main() -> None:
    print("Сценарий: покупка приходит раньше клика")
    print()

    send_payment(
        clid="clid-script-1",
        payout=100.0,
        ts="2026-06-01T12:05:00Z",
    )

    time.sleep(1)

    send_click(
        clid="clid-script-1",
        ad_id=123,
        click_spend=10.5,
        ts="2026-06-01T12:00:00Z",
    )

    print("Ждём, пока outbox worker отправит данные...")
    time.sleep(5)

    show_mock_events()


if __name__ == "__main__":
    main()