from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Click, Payment, Outbox
from app.schemas import ClickEventIn, PaymentEventIn
from app.utils import utcnow, ensure_utc


def acquire_clid_lock(session: Session, clid: str) -> None:
    """
    PostgreSQL advisory lock для обработки событий по конкретному clid.
    В SQLite (для тестов) блокировка не требуется, так как тесты идут в один поток.
    """
    dialect_name = session.get_bind().dialect.name
    
    if dialect_name == "postgresql":
        session.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:clid))"),
            {"clid": clid},
        )


def build_advantage_payload(click: Click, payment: Payment) -> dict:
    """
    Формирует payload для AdVantage.

    Важно:
    - поля payout currency и click spend currency не приходят в событиях,
      поэтому берутся из конфигурации;
    - поле payment_ts используется как в ТЗ.
    """
    return {
        "clid": payment.clid,
        "payout": float(payment.payout),
        "click spend": float(click.click_spend),
        "click ts": ensure_utc(click.click_ts).isoformat(),
        "payment_ts": ensure_utc(payment.payment_ts).isoformat(),
        "payout currency": settings.payout_currency,
        "click spend currency": settings.click_spend_currency,
    }


def process_clid(session: Session, clid: str) -> None:
    """
    Связывает клик и покупки по clid.

    Если клик уже есть и есть покупки, для которых ещё нет outbox-записи,
    создаём outbox-записи на отправку.

    Если клика ещё нет, ничего не отправляем и ждём клик.
    """
    acquire_clid_lock(session, clid)

    click = session.scalar(
        select(Click).where(Click.clid == clid)
    )

    if click is None:
        return

    payments = session.scalars(
        select(Payment)
        .outerjoin(Outbox, Outbox.payment_id == Payment.id)
        .where(
            Payment.clid == clid,
            Outbox.id.is_(None),
        )
    ).all()

    for payment in payments:
        payload = build_advantage_payload(click, payment)

        try:
            with session.begin_nested():
                session.add(
                    Outbox(
                        payment_id=payment.id,
                        payload=payload,
                        status="pending",
                        attempts=0,
                        next_retry_at=utcnow(),
                    )
                )
                session.flush()

        except IntegrityError:
            # Outbox для этой покупки уже существует.
            pass


def receive_click(session: Session, event: ClickEventIn) -> None:
    """
    Обработка входящего клика.

    Правила:
    - клики уникальны по clid;
    - повторный клик с тем же clid игнорируется;
    - после сохранения клика проверяем покупки, которые ждали этот клик.
    """
    try:
        with session.begin_nested():
            session.add(
                Click(
                    clid=event.clid,
                    ad_id=event.ad_id,
                    click_spend=event.click_spend,
                    click_ts=ensure_utc(event.ts),
                )
            )
            session.flush()

    except IntegrityError:
        # Дубликат клика по clid.
        pass

    process_clid(session, event.clid)


def receive_payment(session: Session, event: PaymentEventIn) -> None:
    """
    Обработка входящей покупки.

    Правила:
    - покупки уникальны по паре clid + ts;
    - повторная покупка с той же парой игнорируется;
    - если клик уже есть, создаём outbox на отправку;
    - если клика ещё нет, храним покупку и ждём клик.
    """
    try:
        with session.begin_nested():
            session.add(
                Payment(
                    clid=event.clid,
                    payout=event.payout,
                    payment_ts=ensure_utc(event.ts),
                )
            )
            session.flush()

    except IntegrityError:
        # Дубликат покупки по паре clid + payment_ts.
        pass

    process_clid(session, event.clid)