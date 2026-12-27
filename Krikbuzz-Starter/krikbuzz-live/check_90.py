"""Test a Krikbuzz Starter server you own. Requires the starter's requirements.txt.
Run: python check_90.py
Or:  python check_90.py https://your-own-host --clients 50 --balls 10
"""
import argparse
import asyncio
import json
from time import time
from urllib.request import urlopen
from websockets.asyncio.client import connect


def require(condition, error):
    if not condition:
        raise ValueError(error)


async def check(base, clients, balls):
    base = base.rstrip("/")
    require(base.startswith(("http://", "https://")), "Include http:// or https://")
    ws = base.replace("http", "ws", 1) + "/ws?matchId=demo&since="

    def get(path):
        with urlopen(base + path, timeout=12) as response:
            return json.load(response)

    def latest():
        return next(m for m in get("/api/matches") if m["id"] == "demo")["latest"]["seq"]

    async def read_ball(socket):
        while True:
            event = json.loads(await socket.recv())
            if event.get("type") == "ball":
                require(type(event["seq"]) is int, "Expected an integer seq")
                return event, int(time() * 1000)

    require(get("/api/health") == {"status": "ok"}, "Unexpected health response")
    seq = latest()
    print("Health OK. Testing reconnect from seq", seq, flush=True)
    async with connect(ws + str(seq)) as fan:
        first, _ = await read_ball(fan)
        require(first["seq"] == seq + 1, "First delivery out of order")
    cursor = first["seq"]
    await asyncio.sleep(6.3)
    history = get(f"/api/matches/demo/balls?since={cursor}")["balls"]
    require(len(history) >= 2, "Expected at least two saved deliveries in 6.3 seconds")
    async with connect(ws + str(cursor)) as fan:
        for event in history:
            actual, _ = await read_ball(fan)
            cursor += 1
            require(actual["seq"] == event["seq"] == cursor, "Replay gap or duplicate")
            for key in ["team", "innings", "overs", "runs", "wickets", "outcome"]:
                require(actual[key] == event[key], "Replay differs from storage")
        require((await read_ball(fan))[0]["seq"] == cursor + 1, "Gap after replay")
    print("Replayed", len(history), "missed balls in order and received the next ball.", flush=True)
    print(f"Opening {clients} sockets for {balls} live deliveries...", flush=True)
    sockets = await asyncio.gather(*(connect(ws + str(cursor), open_timeout=18)
                                     for _ in range(clients)), return_exceptions=True)
    connected = [s for s in sockets if not isinstance(s, BaseException)]
    try:
        require(len(connected) == clients, f"Only {len(connected)} of {clients} sockets opened")
        # Start counting after all clients have joined, excluding connection warmup.
        start = latest()

        async def sample(i, socket):
            samples = []
            while len(samples) < balls:
                event, received = await read_ball(socket)
                if event["seq"] <= start:
                    continue
                expected = start + len(samples) + 1
                require(event["seq"] == expected, f"Client {i} expected {expected}, got {event['seq']}")
                samples.append((event, received - event["sentAtMs"]))
            return samples

        results = await asyncio.gather(*(sample(i, s) for i, s in enumerate(connected, 1)))
        reference = [e for e, delay in results[0]]
        require(all([e for e, delay in row] == reference for row in results),
                "Clients received different ball data")
        delays = sorted(delay for row in results for e, delay in row)
        gaps = [b["sentAtMs"] - a["sentAtMs"] for a, b in zip(reference, reference[1:])]
        print(f"PASS order and consistency: {len(delays)} deliveries, seq {start+1} to {start+balls}.")
        print(f"Delay (ms): min {min(delays)}, p95 {delays[(95*len(delays)-1)//100]}, max {max(delays)}.")
        print(f"Longest gap between ball timestamps: {max(gaps)} ms.")
        print("Timing is approximate and requires synchronized server and client clocks.")
        require(min(delays) >= 0, "Negative delay. Check clock synchronization and repeat.")
        require(max(delays) < 1000, "Delay reached 1 second. Check clocks, network and server.")
        require(max(gaps) <= 3000, "Ball interval exceeded 3 seconds.")
        print("PASS sampled timing. This measures the live feed only, not login, chat or AI.")
    finally:
        await asyncio.gather(*(s.close() for s in connected), return_exceptions=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", default="http://127.0.0.1:8000")
    parser.add_argument("--clients", type=int, choices=[50, 80, 90], default=90)
    parser.add_argument("--balls", type=int, default=20)
    args = parser.parse_args()
    if not 2 <= args.balls <= 300:
        parser.error("Choose between 2 and 300 balls.")
    try:
        asyncio.run(asyncio.wait_for(check(args.url, args.clients, args.balls), 65 + 4*args.balls))
    except Exception as exc:
        raise SystemExit(f"Check failed: {type(exc).__name__} {exc}. Verify the server and URL.")
