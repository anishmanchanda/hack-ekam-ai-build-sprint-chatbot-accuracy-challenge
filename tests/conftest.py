import os
import socket
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def free_port():
    for p in range(int(os.getenv("TEST_PORT_FROM", "13782")), 65000):
        with socket.socket() as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # a port that is only closing down is free
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue


PORT = free_port()
os.environ["DEMO_PG"] = f"postgresql://demo@127.0.0.1:{PORT}"
for k in ("LLM_BASE_URL", "LLM_MODEL", "LLM2_BASE_URL", "LLM2_MODEL", "API_KEY"):
    os.environ.pop(k, None)


@pytest.fixture(scope="session", autouse=True)
def server():
    from demo.businesses import build
    seed = ROOT / ".data" / "seed"
    build(seed)
    p = subprocess.Popen(["node", str(ROOT / "demo" / "pgserver.mjs"), str(PORT), str(seed)], stdout=subprocess.DEVNULL)
    for _ in range(100):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", PORT)) == 0:
                break
        time.sleep(0.1)
    yield os.environ["DEMO_PG"]
    p.terminate()
    p.wait(5)


@pytest.fixture
def ask(server):
    from bot import engine

    def go(name, *messages, conv="t"):
        out = [engine.answer(f"{server}/{name}", m, f"{conv}-{name}-{id(messages)}") for m in messages]
        return out[0] if len(out) == 1 else out
    return go
