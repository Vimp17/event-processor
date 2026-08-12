from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends
from sqlalchemy.orm import Session

from app.database import Base, engine, get_session
from app.schemas import ClickEventIn, PaymentEventIn
from app.services.event_service import receive_click, receive_payment


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Для production лучше использовать Alembic-миграции.
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Event Processor",
    lifespan=lifespan,
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/events/click")
def create_click(
    event: ClickEventIn,
    session: Session = Depends(get_session),
) -> dict:
    receive_click(session, event)

    return {
        "status": "accepted",
    }


@app.post("/events/payment")
def create_payment(
    event: PaymentEventIn,
    session: Session = Depends(get_session),
) -> dict:
    receive_payment(session, event)

    return {
        "status": "accepted",
    }