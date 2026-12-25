"""HTTP API and the demo page.

The contest's exact request format is given at kickoff and is not in this folder. `ChatIn` accepts the common names for each field;
if the official spec differs, this class and `chat` are the only places to change.
"""
import hmac
import logging
import os
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, SecretStr, model_validator

from . import db, engine, planner_llm, profile

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="No Cell, No Claim")
ROOT = Path(__file__).resolve().parent.parent


NAMES = {"connection_string": ("connectionString", "database_url", "db_url", "dsn"), "message": ("question", "text", "query"),
         "conversation_id": ("conversationId", "session_id", "sessionId", "chat_id")}


class ConnectIn(BaseModel):
    connection_string: SecretStr = Field(max_length=2000)

    @model_validator(mode="before")
    @classmethod
    def other_names(cls, data):
        if isinstance(data, dict):
            for want, others in NAMES.items():
                for o in others:
                    if want not in data and o in data:
                        data = {**data, want: data[o]}
        return data


class ChatIn(ConnectIn):
    message: str = Field(max_length=4000)
    conversation_id: str | None = Field(None, max_length=200)
    debug: bool = False


@app.exception_handler(RequestValidationError)
async def bad_request(_, e):
    # The default error echoes the input, which could repeat a connection string.
    return JSONResponse({"detail": [{"field": ".".join(map(str, x["loc"])), "problem": x["msg"]} for x in e.errors()]}, 422)


def allow(key):
    want = os.getenv("API_KEY")
    if want and not hmac.compare_digest((key or "").encode(), want.encode()):
        raise HTTPException(401, "missing or wrong X-API-Key")


@app.get("/health")
def health():
    return {"ok": True, "planner": "rules + optional model" if planner_llm.enabled() else "rules only"}


@app.post("/chat")
def chat(body: ChatIn, x_api_key: str | None = Header(None)):
    allow(x_api_key)
    a = engine.answer(body.connection_string.get_secret_value(), body.message, body.conversation_id)
    out = {"reply": a.text, "handoff": a.handoff, "kind": a.kind, "conversation_id": body.conversation_id}
    if body.debug:
        out |= {"parts": a.parts, "sql": a.sql, "params": a.params, "columns": a.columns, "rows": a.rows, "ms": a.ms, "plan": a.plan.model_dump() if a.plan else None}
    return out


@app.post("/schema")
def schema(body: ConnectIn, x_api_key: str | None = Header(None)):
    allow(x_api_key)
    try:
        return profile.get(body.connection_string.get_secret_value(), fresh=True).summary()
    except db.DatabaseUnavailable as e:
        raise HTTPException(502, str(e)) from None


@app.get("/")
def home():
    return FileResponse(ROOT / "web" / "index.html")


if os.getenv("DEMO_PG"):
    from demo.routes import router
    app.include_router(router)
