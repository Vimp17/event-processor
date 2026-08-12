from datetime import datetime, timezone, timedelta
from app.utils import ensure_utc
from app.models import Outbox, Click, Payment
from app.workers.outbox_worker import (
    calculate_next_retry,
    finalize_success,
    finalize_error,
    claim_records,
)


class TestCalculateNextRetry:
    def test_first_attempt_small_delay(self):
        now = datetime.now(timezone.utc)
        next_retry = calculate_next_retry(1)

        assert next_retry > now
        # 2^1 = 2 seconds
        diff = (next_retry - now).total_seconds()
        assert 1 < diff < 5

    def test_exponential_backoff(self):
        retry_1 = calculate_next_retry(1)
        retry_2 = calculate_next_retry(2)
        retry_3 = calculate_next_retry(3)

        assert retry_2 > retry_1
        assert retry_3 > retry_2

    def test_max_delay_capped(self):
        from app.config import settings

        retry_huge = calculate_next_retry(100)
        now = datetime.now(timezone.utc)
        diff = (retry_huge - now).total_seconds()

        # Не должно превышать максимальную задержку
        assert diff <= settings.outbox_max_retry_delay_seconds + 1


class TestClaimRecords:
    def test_claims_pending_records(self, db_session):
        # Создаём pending запись
        outbox = Outbox(
            payment_id=1,
            payload={"test": "data"},
            status="pending",
            attempts=0,
            next_retry_at=datetime.now(timezone.utc),
        )
        db_session.add(outbox)
        db_session.commit()

        # Перенастраиваем SessionLocal для воркера на тестовую БД
        from app import workers
        from app.workers import outbox_worker

        from sqlalchemy.orm import sessionmaker

        original_session_local = outbox_worker.SessionLocal
        TestSession = sessionmaker(bind=db_session.get_bind())

        try:
            outbox_worker.SessionLocal = TestSession

            claimed = claim_records(limit=10)

            assert len(claimed) == 1
            record_id, payload, attempts = claimed[0]

            assert record_id == outbox.id
            assert payload == {"test": "data"}
            assert attempts == 1
        finally:
            outbox_worker.SessionLocal = original_session_local

    def test_does_not_claim_sent_records(self, db_session):
        outbox = Outbox(
            payment_id=1,
            payload={"test": "data"},
            status="sent",
            attempts=1,
            next_retry_at=datetime.now(timezone.utc),
        )
        db_session.add(outbox)
        db_session.commit()

        from app.workers import outbox_worker
        from sqlalchemy.orm import sessionmaker

        original = outbox_worker.SessionLocal
        TestSession = sessionmaker(bind=db_session.get_bind())

        try:
            outbox_worker.SessionLocal = TestSession
            claimed = claim_records(limit=10)
            assert len(claimed) == 0
        finally:
            outbox_worker.SessionLocal = original

    def test_does_not_claim_future_retry(self, db_session):
        future = datetime.now(timezone.utc) + timedelta(hours=1)

        outbox = Outbox(
            payment_id=1,
            payload={"test": "data"},
            status="error",
            attempts=1,
            next_retry_at=future,
        )
        db_session.add(outbox)
        db_session.commit()

        from app.workers import outbox_worker
        from sqlalchemy.orm import sessionmaker

        original = outbox_worker.SessionLocal
        TestSession = sessionmaker(bind=db_session.get_bind())

        try:
            outbox_worker.SessionLocal = TestSession
            claimed = claim_records(limit=10)
            assert len(claimed) == 0
        finally:
            outbox_worker.SessionLocal = original


class TestFinalizeSuccess:
    def test_marks_record_as_sent(self, db_session):
        outbox = Outbox(
            payment_id=1,
            payload={"test": "data"},
            status="processing",
            attempts=1,
            next_retry_at=datetime.now(timezone.utc),
        )
        db_session.add(outbox)
        db_session.commit()

        from app.workers import outbox_worker
        from sqlalchemy.orm import sessionmaker

        original = outbox_worker.SessionLocal
        TestSession = sessionmaker(bind=db_session.get_bind())

        try:
            outbox_worker.SessionLocal = TestSession
            finalize_success(outbox.id)

            db_session.refresh(outbox)
            assert outbox.status == "sent"
        finally:
            outbox_worker.SessionLocal = original


class TestFinalizeError:
    def test_marks_record_as_error_with_backoff(self, db_session):
        outbox = Outbox(
            payment_id=1,
            payload={"test": "data"},
            status="processing",
            attempts=1,
            next_retry_at=datetime.now(timezone.utc),
        )
        db_session.add(outbox)
        db_session.commit()

        from app.workers import outbox_worker
        from sqlalchemy.orm import sessionmaker

        original = outbox_worker.SessionLocal
        TestSession = sessionmaker(bind=db_session.get_bind())

        try:
            outbox_worker.SessionLocal = TestSession
            finalize_error(
                record_id=outbox.id,
                attempts=2,
                status_code=500,
                details="Server Error",
            )

            db_session.refresh(outbox)
            assert outbox.status == "error"
            assert "500" in (outbox.last_error or "")
            assert ensure_utc(outbox.next_retry_at) > datetime.now(timezone.utc) - timedelta(seconds=1)
        finally:
            outbox_worker.SessionLocal = original