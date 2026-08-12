from fastapi.testclient import TestClient


class TestHealthEndpoint:
    def test_health_check(self, client: TestClient):
        response = client.get("/health")

        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


class TestClickEndpoint:
    def test_create_click_success(
        self,
        client: TestClient,
        sample_click_payload: dict,
    ):
        response = client.post("/events/click", json=sample_click_payload)

        assert response.status_code == 200
        assert response.json() == {"status": "accepted"}

    def test_duplicate_click_ignored(
        self,
        client: TestClient,
        sample_click_payload: dict,
    ):
        # Первый клик должен пройти
        response1 = client.post("/events/click", json=sample_click_payload)
        assert response1.status_code == 200

        # Повторный клик с тем же clid должен быть проигнорирован
        response2 = client.post("/events/click", json=sample_click_payload)
        assert response2.status_code == 200
        assert response2.json() == {"status": "accepted"}

    def test_click_with_different_clid_accepted(
        self,
        client: TestClient,
        sample_click_payload: dict,
    ):
        client.post("/events/click", json=sample_click_payload)

        different_payload = sample_click_payload.copy()
        different_payload["clid"] = "different-click"

        response = client.post("/events/click", json=different_payload)
        assert response.status_code == 200

    def test_click_validation_missing_clid(self, client: TestClient):
        invalid_payload = {
            "ad id": 123,
            "click spend": 10.5,
            "ts": "2026-06-01T12:00:00Z",
        }

        response = client.post("/events/click", json=invalid_payload)
        assert response.status_code == 422

    def test_click_validation_invalid_ts(self, client: TestClient):
        invalid_payload = {
            "clid": "test",
            "ad id": 123,
            "click spend": 10.5,
            "ts": "not-a-date",
        }

        response = client.post("/events/click", json=invalid_payload)
        assert response.status_code == 422


class TestPaymentEndpoint:
    def test_create_payment_success(
        self,
        client: TestClient,
        sample_payment_payload: dict,
    ):
        response = client.post("/events/payment", json=sample_payment_payload)

        assert response.status_code == 200
        assert response.json() == {"status": "accepted"}

    def test_duplicate_payment_ignored(
        self,
        client: TestClient,
        sample_payment_payload: dict,
    ):
        # Первая покупка
        response1 = client.post("/events/payment", json=sample_payment_payload)
        assert response1.status_code == 200

        # Повторная покупка с тем же clid+ts
        response2 = client.post("/events/payment", json=sample_payment_payload)
        assert response2.status_code == 200

    def test_payment_with_different_ts_accepted(
        self,
        client: TestClient,
        sample_payment_payload: dict,
    ):
        client.post("/events/payment", json=sample_payment_payload)

        # Новый ts = новая покупка
        different_payload = sample_payment_payload.copy()
        different_payload["ts"] = "2026-06-02T12:05:00Z"

        response = client.post("/events/payment", json=different_payload)
        assert response.status_code == 200

    def test_payment_validation_missing_payout(self, client: TestClient):
        invalid_payload = {
            "clid": "test",
            "ts": "2026-06-01T12:00:00Z",
        }

        response = client.post("/events/payment", json=invalid_payload)
        assert response.status_code == 422


class TestOutOfOrderEvents:
    """
    Тест ключевого требования ТЗ:
    данные могут приходить с задержкой (покупка раньше клика).
    """

    def test_payment_before_click_creates_outbox(
        self,
        client: TestClient,
        sample_click_payload: dict,
        sample_payment_payload: dict,
        db_session,
    ):
        # 1. Сначала приходит покупка
        payment_response = client.post(
            "/events/payment",
            json=sample_payment_payload,
        )
        assert payment_response.status_code == 200

        # 2. Потом приходит клик
        click_response = client.post(
            "/events/click",
            json=sample_click_payload,
        )
        assert click_response.status_code == 200

        # 3. Проверяем, что в outbox создана запись на отправку
        from app.models import Outbox

        outbox_records = db_session.query(Outbox).all()
        assert len(outbox_records) == 1

        payload = outbox_records[0].payload
        assert payload["clid"] == "test-click-1"
        assert payload["payout"] == 100.0
        assert payload["click spend"] == 10.5

    def test_click_before_payment_creates_outbox(
        self,
        client: TestClient,
        sample_click_payload: dict,
        sample_payment_payload: dict,
        db_session,
    ):
        # 1. Сначала приходит клик
        click_response = client.post(
            "/events/click",
            json=sample_click_payload,
        )
        assert click_response.status_code == 200

        # 2. Потом приходит покупка
        payment_response = client.post(
            "/events/payment",
            json=sample_payment_payload,
        )
        assert payment_response.status_code == 200

        # 3. Проверяем outbox
        from app.models import Outbox

        outbox_records = db_session.query(Outbox).all()
        assert len(outbox_records) == 1

    def test_multiple_payments_one_click(
        self,
        client: TestClient,
        sample_click_payload: dict,
        db_session,
    ):
        # Отправляем клик
        client.post("/events/click", json=sample_click_payload)

        # Отправляем несколько покупок с разным ts
        for i in range(3):
            payment = {
                "clid": "test-click-1",
                "payout": 100.0 + i,
                "ts": f"2026-06-0{i+1}T12:00:00Z",
            }
            client.post("/events/payment", json=payment)

        # Должны быть 3 записи в outbox
        from app.models import Outbox

        outbox_records = db_session.query(Outbox).all()
        assert len(outbox_records) == 3