from datetime import datetime, timezone

from app.models import Click, Payment, Outbox
from app.schemas import ClickEventIn, PaymentEventIn
from app.services.event_service import (
    receive_click,
    receive_payment,
    build_advantage_payload,
)


class TestReceiveClick:
    def test_new_click_saved(self, db_session):
        event = ClickEventIn(
            clid="unique-click",
            ad_id=100,
            click_spend=5.0,
            ts=datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc),
        )

        receive_click(db_session, event)
        db_session.commit()

        clicks = db_session.query(Click).all()
        assert len(clicks) == 1
        assert clicks[0].clid == "unique-click"
        assert clicks[0].ad_id == 100

    def test_duplicate_click_not_saved(self, db_session):
        event = ClickEventIn(
            clid="duplicate-click",
            ad_id=100,
            click_spend=5.0,
            ts=datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc),
        )

        receive_click(db_session, event)
        db_session.commit()

        # Пытаемся сохранить тот же clid с другими данными
        event2 = ClickEventIn(
            clid="duplicate-click",
            ad_id=999,
            click_spend=999.0,
            ts=datetime(2026, 6, 2, 12, 0, tzinfo=timezone.utc),
        )

        receive_click(db_session, event2)
        db_session.commit()

        clicks = db_session.query(Click).all()
        assert len(clicks) == 1
        # Данные должны остаться от первого клика
        assert clicks[0].ad_id == 100


class TestReceivePayment:
    def test_new_payment_saved(self, db_session):
        event = PaymentEventIn(
            clid="click-1",
            payout=100.0,
            ts=datetime(2026, 6, 1, 12, 5, tzinfo=timezone.utc),
        )

        receive_payment(db_session, event)
        db_session.commit()

        payments = db_session.query(Payment).all()
        assert len(payments) == 1
        assert payments[0].clid == "click-1"
        assert payments[0].payout == 100.0

    def test_duplicate_payment_not_saved(self, db_session):
        ts = datetime(2026, 6, 1, 12, 5, tzinfo=timezone.utc)

        event1 = PaymentEventIn(clid="click-1", payout=100.0, ts=ts)
        receive_payment(db_session, event1)
        db_session.commit()

        event2 = PaymentEventIn(clid="click-1", payout=999.0, ts=ts)
        receive_payment(db_session, event2)
        db_session.commit()

        payments = db_session.query(Payment).all()
        assert len(payments) == 1

    def test_same_clid_different_ts_saves_both(self, db_session):
        event1 = PaymentEventIn(
            clid="click-1",
            payout=100.0,
            ts=datetime(2026, 6, 1, 12, 5, tzinfo=timezone.utc),
        )
        receive_payment(db_session, event1)
        db_session.commit()

        event2 = PaymentEventIn(
            clid="click-1",
            payout=200.0,
            ts=datetime(2026, 6, 2, 12, 5, tzinfo=timezone.utc),
        )
        receive_payment(db_session, event2)
        db_session.commit()

        payments = db_session.query(Payment).all()
        assert len(payments) == 2


class TestBuildAdvantagePayload:
    def test_payload_structure(self, db_session):
        click = Click(
            clid="test-clid",
            ad_id=100,
            click_spend=10.5,
            click_ts=datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc),
        )
        payment = Payment(
            clid="test-clid",
            payout=100.0,
            payment_ts=datetime(2026, 6, 1, 12, 5, tzinfo=timezone.utc),
        )

        payload = build_advantage_payload(click, payment)

        assert payload["clid"] == "test-clid"
        assert payload["payout"] == 100.0
        assert payload["click spend"] == 10.5
        assert "click ts" in payload
        assert "payment_ts" in payload
        assert "payout currency" in payload
        assert "click spend currency" in payload