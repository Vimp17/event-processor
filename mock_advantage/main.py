import os

from fastapi import FastAPI, HTTPException, Request


app = FastAPI(title="Mock AdVantage")

received_events: list[dict] = []

failures_left = int(os.getenv("MOCK_INITIAL_FAILURES", "0"))


@app.post("/api/v3/click/")
async def receive_click(request: Request):
    global failures_left

    auth_header = request.headers.get("Authorization", "")

    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Unauthorized",
        )

    try:
        payload = await request.json()
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid JSON",
        )

    if failures_left > 0:
        failures_left -= 1
        raise HTTPException(
            status_code=500,
            detail="Mock AdVantage temporary failure",
        )

    received_events.append(payload)

    return {
        "status": "ok",
    }


@app.get("/mock/events")
def get_events():
    return {
        "count": len(received_events),
        "events": received_events,
    }


@app.get("/mock/state")
def get_state():
    return {
        "failures_left": failures_left,
    }


@app.post("/mock/failures/{count}")
def set_failures(count: int):
    global failures_left

    failures_left = count

    return {
        "failures_left": failures_left,
    }