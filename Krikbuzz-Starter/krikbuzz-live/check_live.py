"""Use only on your own server. Example: python check_live.py http://127.0.0.1:8000"""
import asyncio
import json
import sys
from time import time
from urllib.request import urlopen
from websockets.asyncio.client import connect

base = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")


def get(path):
    with urlopen(base + path, timeout=12) as response:
        return json.load(response)


def join(seq):
    url = base.replace("http", "ws", 1) + "/ws?matchId=demo&since=" + str(seq)
    return connect(url, open_timeout=15)


async def receive(socket):
    while True:
        msg = json.loads(await socket.recv())
        if msg["type"] == "ball":
            return msg, int(time() * 1000) - msg["sentAtMs"]


async def check():
    assert get("/api/health") == {"status": "ok"}
    seq = get("/api/matches")[0]["latest"]["seq"]
    async with join(seq) as fan:
        first, _ = await receive(fan)
        assert first["seq"] == seq + 1
    await asyncio.sleep(5.4)
    saved = get("/api/matches/demo/balls?since=" + str(seq + 1))["balls"]
    assert len(saved) >= 2
    async with join(seq + 1) as fan:
        for ball in saved:
            assert (await receive(fan))[0] == ball
        assert (await receive(fan))[0]["seq"] == saved[-1]["seq"] + 1
    print("Health, history, reconnect replay and next live delivery passed.")
    connections = await asyncio.gather(*(join(saved[-1]["seq"]) for _ in range(50)))
    try:
        # Ignore earlier events while clients were still joining.
        start = get("/api/matches")[0]["latest"]["seq"]
        async def sample(fan):
            timings = []
            while len(timings) < 5:
                ball, latency = await receive(fan)
                if ball["seq"] <= start:
                    continue
                assert ball["seq"] == start + len(timings) + 1
                timings.append(latency)
            return timings
        results = await asyncio.gather(*(sample(s) for s in connections))
        times = [t for client in results for t in client]
        print(f"50 clients x 5 live balls, ordered. Observed delay {min(times)}–{max(times)} ms.")
        print("Timing assumes the server and test machine clocks agree.")
        assert min(times) >= 0 and max(times) < 1000, "Check clock sync and delivery delays."
    finally:
        await asyncio.gather(*(s.close() for s in connections))


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(check(), 65))
