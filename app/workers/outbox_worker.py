import logging
import time
from datetime import timedelta

from sqlalchemy import select, update

from app.clients.advantage_client import AdvantageClient
from app.config import settings
from app.database import SessionLocal, Base, engine
from app.models import Click, Payment, Outbox
from app.utils import utcnow


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("outbox_worker")

client = AdvantageClient()


def calculate_next_retry(attempts: int):
    """
    Exponential backoff.

    attempts = 1 -> 2 seconds
    attempts = 2 -> 4 seconds
    attempts = 3 -> 8 seconds
    ...
    max delay берётся из настроек.
    """
    delay_seconds = min(
        2 ** attempts,
        settings.outbox_max_retry_delay_seconds,
    )

    return utcnow() + timedelta(seconds=delay_seconds)


def recover_stale_processing(session) -> None:
    """
    Если запись надолго осталась в статусе processing,
    возвращаем её в error, чтобы повторить позже.
    """
    stale_before = utcnow() - timedelta(
        minutes=settings.outbox_processing_timeout_minutes
    )

    result = session.execute(
        update(Outbox)
        .where(Outbox.status == "processing")
        .where(Outbox.updated_at < stale_before)
        .values(
            status="error",
            last_error="processing timeout",
            next_retry_at=utcnow(),
            updated_at=utcnow(),
        )
    )

    if result.rowcount:
        logger.warning(
            "Recovered %s stale processing outbox records",
            result.rowcount,
        )


def claim_records(limit: int) -> list[tuple[int, dict, int]]:
    """
    Выбираем записи, которые готовы к отправке,
    блокируем их через FOR UPDATE SKIP LOCKED
    и переводим в статус processing.
    """
    with SessionLocal() as session:
        with session.begin():
            recover_stale_processing(session)

            records = session.scalars(
                select(Outbox)
                .where(Outbox.status.in_(["pending", "error"]))
                .where(Outbox.next_retry_at <= utcnow())
                .order_by(Outbox.next_retry_at)
                .limit(limit)
                .with_for_update(skip_locked=True)
            ).all()

            claimed: list[tuple[int, dict, int]] = []
            now = utcnow()

            for record in records:
                record.status = "processing"
                record.attempts = (record.attempts or 0) + 1
                record.updated_at = now

                claimed.append(
                    (
                        record.id,
                        record.payload,
                        record.attempts,
                    )
                )

            if claimed:
                logger.info("Claimed %s outbox records", len(claimed))

            return claimed


def finalize_success(record_id: int) -> None:
    with SessionLocal() as session:
        with session.begin():
            result = session.execute(
                update(Outbox)
                .where(Outbox.id == record_id)
                .where(Outbox.status == "processing")
                .values(
                    status="sent",
                    last_error=None,
                    updated_at=utcnow(),
                )
            )

            if result.rowcount == 0:
                logger.warning(
                    "Outbox record %s was not finalized as sent",
                    record_id,
                )


def finalize_error(
    record_id: int,
    attempts: int,
    status_code: int | None,
    details: str,
) -> None:
    message = f"status_code={status_code}, details={details}"[:2000]
    next_retry_at = calculate_next_retry(attempts)

    with SessionLocal() as session:
        with session.begin():
            result = session.execute(
                update(Outbox)
                .where(Outbox.id == record_id)
                .where(Outbox.status == "processing")
                .values(
                    status="error",
                    last_error=message,
                    next_retry_at=next_retry_at,
                    updated_at=utcnow(),
                )
            )

            if result.rowcount == 0:
                logger.warning(
                    "Outbox record %s was not finalized as error",
                    record_id,
                )


def run() -> None:
    Base.metadata.create_all(bind=engine)
    logger.info("Outbox worker started")

    while True:
        claimed = claim_records(settings.outbox_batch_size)

        for record_id, payload, attempts in claimed:
            try:
                ok, status_code, details = client.send(payload)

            except Exception as exc:
                ok = False
                status_code = None
                details = str(exc)

            if ok:
                logger.info("Outbox record %s sent", record_id)
                finalize_success(record_id)
            else:
                logger.warning(
                    "Outbox record %s failed: status_code=%s, details=%s",
                    record_id,
                    status_code,
                    details[:200],
                )
                finalize_error(
                    record_id=record_id,
                    attempts=attempts,
                    status_code=status_code,
                    details=details,
                )

        if not claimed:
            time.sleep(settings.outbox_worker_interval_seconds)


if __name__ == "__main__":
    run()