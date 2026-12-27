"""HTTP API. /connect and /chat follow the contest contract exactly. The demo page has its own routes, on only when a demo database is set."""
import base64
import hashlib
import hmac
import ipaddress
import logging
import os
import re
import socket
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx

from cryptography.fernet import Fernet, InvalidToken
from fastapi import FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from psycopg.conninfo import conninfo_to_dict
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field, SecretStr

from . import agent, db, engine, profile

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)


def stay_awake(url):
    """A free host stops a service that gets no requests for 15 minutes, and starting again takes about a minute."""
    while True:
        time.sleep(600)
        try:
            httpx.get(url + "/health", timeout=20)
        except httpx.HTTPError:
            pass


@asynccontextmanager
async def life(_):
    if os.getenv("RENDER_EXTERNAL_URL"):
        threading.Thread(target=stay_awake, args=(os.environ["RENDER_EXTERNAL_URL"],), daemon=True).start()
    yield


app = FastAPI(title="No Cell, No Claim", lifespan=life)
ROOT = Path(__file__).resolve().parent.parent
# The source_id is the connection string, encrypted, so a restart in the middle of scoring loses nothing and nothing is written down.
SEAL = Fernet(base64.urlsafe_b64encode(hashlib.sha256((os.getenv("SOURCE_SECRET") or os.urandom(32).hex()).encode()).digest()))


CONNECT_WAIT, CHAT_WAIT = 50, 27  # seconds; the contest allows 60 and 30


class ConnectIn(BaseModel):
    db_url: SecretStr = Field(max_length=2000)


def text_up_to(n):
    """A number, nothing or a very long text is still a customer waiting for a reply, so it is not refused."""
    return Annotated[str, BeforeValidator(lambda v: "" if v is None else str(v).replace("\x00", " ")[:n])]


class ChatIn(BaseModel):
    source_id: str = Field(max_length=6000)
    session_id: text_up_to(300) = ""
    message: text_up_to(8000) = ""


@app.exception_handler(RequestValidationError)
async def bad_request(_, e):
    # The default error echoes the input, which could repeat a connection string.
    return JSONResponse({"detail": [{"field": ".".join(map(str, x["loc"])), "problem": x["msg"]} for x in e.errors()]}, 422)


def reachable(dsn):
    """On the public server, refuse addresses inside our own network."""
    if not re.match(r"\s*postgres(ql)?(\+\w+)?://", dsn):
        raise HTTPException(422, "db_url must be a postgresql:// address")
    if os.getenv("PUBLIC_ONLY"):
        try:
            host = conninfo_to_dict(db.clean(dsn)).get("host") or ""
            ok = host and all(ipaddress.ip_address(a[4][0]).is_global for a in socket.getaddrinfo(host, None))
        except Exception:
            ok = False
        if not ok:
            raise HTTPException(422, "db_url must be a public address")


@app.get("/health")
def health():
    return {"ok": True, "model": agent.enabled()}


@app.post("/connect")
def connect(body: ConnectIn):
    dsn = body.db_url.get_secret_value()
    reachable(dsn)
    def read():
        try:
            agent.prepare(dsn)
        except Exception as e:
            logging.getLogger("bot").warning("connect: %s", e if isinstance(e, db.DatabaseUnavailable) else type(e).__name__)  # still answer: the first message tries again

    reading = threading.Thread(target=read, daemon=True)
    reading.start()
    reading.join(CONNECT_WAIT)  # a giant database goes on being read while the caller gets the reply it is owed
    return {"source_id": SEAL.encrypt(dsn.encode()).decode()}


@app.post("/chat")
def chat(body: ChatIn):
    try:
        dsn = SEAL.decrypt(body.source_id.encode()).decode()
    except InvalidToken:
        return {"answer": "I can't reach our records right now. " + agent.TEAM, "handoff": True}
    got = []
    work = threading.Thread(target=lambda: got.append(agent.answer(dsn, body.message, body.session_id)), daemon=True)
    work.start()
    work.join(CHAT_WAIT)  # agent.answer keeps its own time; this is for a database that does not answer
    if not got:
        return {"answer": "I can't confirm that right now. " + agent.TEAM, "handoff": True}
    text, off, _ = got[0]
    return {"answer": text, "handoff": bool(off)}


@app.get("/try")
def try_it():
    return FileResponse(ROOT / "web" / "try.html")


if not os.getenv("DEMO_PG"):
    app.get("/")(try_it)

if os.getenv("DEMO_PG"):
    from demo.routes import router
    app.include_router(router)

    class DemoIn(BaseModel):
        connection_string: SecretStr = Field(max_length=2000)
        message: str = Field("", max_length=4000)
        conversation_id: str | None = Field(None, max_length=200)

    def allow(key):
        want = os.getenv("API_KEY")
        if want and not hmac.compare_digest((key or "").encode(), want.encode()):
            raise HTTPException(401, "missing or wrong X-API-Key")

    @app.post("/demo/chat")
    def demo_chat(body: DemoIn, x_api_key: str | None = Header(None)):
        """The rule planner alone, with its working shown. The page uses it."""
        allow(x_api_key)
        a = engine.answer(body.connection_string.get_secret_value(), body.message, body.conversation_id)
        return {"reply": a.text, "handoff": a.handoff, "kind": a.kind, "conversation_id": body.conversation_id, "parts": a.parts, "sql": a.sql, "params": a.params,
                "columns": a.columns, "rows": a.rows, "ms": a.ms, "plan": a.plan.model_dump() if a.plan else None}

    @app.post("/schema")
    def schema(body: DemoIn, x_api_key: str | None = Header(None)):
        allow(x_api_key)
        try:
            return profile.get(body.connection_string.get_secret_value(), fresh=True).summary()
        except db.DatabaseUnavailable as e:
            raise HTTPException(502, str(e)) from None

    @app.get("/")
    def home():
        return FileResponse(ROOT / "web" / "index.html")
