const byId = id => document.getElementById(id);
let last = 0;
let socket;
let paused = false;
let retry;

// Render text safely. The server already calculated the score.
function show(ball) {
  if (ball.seq <= last) return;
  if (last && ball.seq !== last + 1) {
    socket.close(); // reconnect from the last complete event
    return;
  }
  if (!last) byId("feed").replaceChildren();
  last = ball.seq;
  byId("team").textContent = ball.team + " batting";
  byId("score").textContent = ball.runs + "/" + ball.wickets;
  byId("overs").textContent = ball.overs;
  byId("rate").textContent = ball.runRate.toFixed(2);
  const target = ball.target ? " · Target " + ball.target : "";
  byId("detail").textContent = "Game " + ball.game + " · Innings " + ball.innings + target + " · #" + last;
  const row = document.createElement("li");
  const chip = document.createElement("span");
  chip.className = "chip";
  if (["4", "6"].includes(ball.outcome)) chip.classList.add("boundary");
  if (ball.outcome === "W") chip.classList.add("wicket");
  chip.textContent = ball.outcome;
  const name = document.createElement("strong");
  name.textContent = ball.batter;
  const number = document.createElement("small");
  number.textContent = "#" + last;
  row.append(number, chip, name, ball.team + " " + ball.runs + "/" + ball.wickets);
  const feed = byId("feed");
  feed.prepend(row);
  if (feed.children.length > 12) feed.lastChild.remove();
}

function connect() {
  if (paused) return;
  const scheme = location.protocol === "https:" ? "wss://" : "ws://";
  socket = new WebSocket(scheme + location.host + "/ws?matchId=demo&since=" + last);
  socket.onopen = () => {
    byId("status").textContent = "● Live";
    byId("pause").disabled = false;
  };
  socket.onmessage = event => {
    const data = JSON.parse(event.data);
    if (data.type === "ball") show(data);
  };
  socket.onclose = () => {
    if (paused) return;
    byId("status").textContent = "Reconnecting…";
    retry = setTimeout(connect, 1200);
  };
}

byId("pause").onclick = () => {
  paused = !paused;
  byId("pause").textContent = paused ? "Resume connection" : "Pause connection";
  if (paused) {
    clearTimeout(retry);
    socket.onclose = null;
    socket.onmessage = null;
    socket.close();
    byId("status").textContent = "Paused";
  } else connect();
};

async function start() {
  try {
    // First visit loads recent balls only. A reconnect retrieves every missing ball.
    const response = await fetch("/api/matches");
    if (!response.ok) throw new Error("Cannot load matches");
    const matches = await response.json();
    last = Math.max(0, (matches[0].latest?.seq || 0) - 12);
    byId("feed").replaceChildren();
    connect();
  } catch {
    byId("status").textContent = "Retrying…";
    retry = setTimeout(start, 2000);
  }
}
start();
