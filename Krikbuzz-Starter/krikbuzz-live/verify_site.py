"""Check one deployed Krikbuzz instance. No signup, admin actions or chat posts."""
import argparse
import re
import time

import httpx

from match_ai import REFUSAL, recorded_answer
from moderation import AI_SOURCES


def require(ok, message):
    if not ok:
        raise SystemExit("FAIL " + message)


def check(site, require_ai):
    def get(path):
        return site.get(path).raise_for_status()

    require(get("/api/health").json() == {"status": "ok"}, "health response")
    page = get("/").text
    assets = re.findall(r'(?:src|href)="(/assets/[^"]+)"', page)
    require(len(assets) >= 2 and "Krikbuzz" in page, "built website")
    for asset in assets + ["/swagger/swagger-ui-bundle.js", "/swagger/swagger-ui.css"]:
        require("text/html" not in get(asset).headers["content-type"], asset)
    require("SwaggerUIBundle" in get("/docs").text, "API docs")
    print("PASS health, React files and Swagger")
    path = "/api/matches/demo"
    def match():
        return next(m for m in get("/api/matches").json() if m["id"] == "demo")
    start = match()
    first = (start["latest"] or {}).get("seq", 0)
    for _ in range(12):
        time.sleep(0.5)
        current = match()
        if (current["latest"] or {}).get("seq", 0) > first:
            break
    else:
        raise SystemExit("FAIL simulator did not advance")
    get(path + "/leaderboard")
    get(path + "/chat")
    print("PASS simulator, leaderboard and chat reads")
    def ask(question):
        return site.post(path + "/ask", json={"question": question}).raise_for_status()
    bad = ask("Who is the top scorer in football?")
    require(bad.json()["answer"] == REFUSAL and bad.headers["X-Answer-Source"] == "refused",
            "unrelated question was not refused")
    question = "Who is the top scorer?"
    result = ask(question)
    seq = int(result.headers["X-Match-Seq"])
    game = int(result.headers["X-Match-Game"])
    rows = get(path + "/balls?since=" + str(current["gameSince"])).json()["balls"]
    snapshot = [b for b in rows if b["game"] == game and b["seq"] <= seq]
    require(snapshot and snapshot[-1]["seq"] == seq, "answer snapshot")
    fact = recorded_answer(question, snapshot)
    require(fact and result.json()["answer"] in (fact, "From the scorecard — " + fact),
            "top scorer does not match stored balls")
    source = result.headers["X-Answer-Source"]
    print("PASS refusal and scorecard check at seq", seq, "using", source)
    lines = get(path + "/commentary").json()["lines"]
    print("Commentary sources in current game", sorted({r["source"] for r in lines}))
    if require_ai:
        require(source in AI_SOURCES, "no live AI answer")
        # Require a fresh AI line for each of at least three sampled balls,
        # not just one cached outcome. Only use deliveries old enough to render.
        deadline = time.monotonic() + 55
        while time.monotonic() < deadline:
            current = match()
            recent = get(path + "/balls?since=" + str(current["gameSince"])).json()["balls"]
            eligible = [b for b in recent if time.time()*1000 - b.get("sentAtMs", 0) >= 25000]
            sample = eligible[-3:]
            data = get(path + "/commentary").json()
            generated = {r["ballSeq"]: r for r in data["lines"] if r["source"] in AI_SOURCES}
            if len(sample) == 3 and all(b["seq"] in generated and
                    f"{b['runs']}/{b['wickets']}" in generated[b["seq"]]["line"] for b in sample):
                print("PASS fresh AI commentary for all 3 sampled deliveries",
                      [b["seq"] for b in sample])
                break
            time.sleep(1)
        else:
            raise SystemExit("FAIL fresh AI coverage missing in a 3-ball sample. Check API quota and connectivity.")
        print("PASS live AI answer and sampled per-ball AI commentary. Check moderation separately.")
    else:
        print("AI was not required for this run. Use --require-ai to reject local answers.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", default="http://127.0.0.1:8000")
    parser.add_argument("--require-ai", action="store_true")
    args = parser.parse_args()
    with httpx.Client(base_url=args.url, timeout=20) as client:
        check(client, args.require_ai)
