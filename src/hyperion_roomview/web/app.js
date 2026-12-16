"use strict";

// The room view page: follows the server's WebSocket and draws every output's level.

const FLOOR_DB = -60;
const SILENCE_DB = -96;

const statusText = {
  connecting: "Connecting to the Hyperion…",
  live: "Meters live",
  lost: "Hyperion not answering, retrying…",
  stopped: "Meters stopped",
  offline: "Room view server not reachable, retrying…",
};

const els = {
  status: document.getElementById("status"),
  outputs: document.getElementById("outputs"),
  unused: document.getElementById("unused"),
  reset: document.getElementById("reset-peaks"),
  template: document.getElementById("output-row"),
};

let socket = null;
let retryDelay = 1000;
let rows = new Map(); // output number -> its row's elements

function percent(db) {
  const share = (Math.max(FLOOR_DB, Math.min(0, db)) - FLOOR_DB) / -FLOOR_DB;
  return `${(share * 100).toFixed(1)}%`;
}

function showStatus(status) {
  els.status.textContent = statusText[status] ?? status;
  els.status.className = `pill ${status === "live" ? "live" : status === "lost" || status === "offline" ? "lost" : ""}`;
}

function showOutputs(outputs) {
  els.outputs.replaceChildren();
  rows = new Map();
  for (const output of outputs.filter((o) => o.enabled)) {
    const row = els.template.content.firstElementChild.cloneNode(true);
    row.querySelector(".number").textContent = output.number;
    row.querySelector(".name").textContent = output.name;
    row.querySelector(".type").textContent = output.type;
    els.outputs.append(row);
    rows.set(output.number, {
      row,
      level: row.querySelector(".level"),
      peak: row.querySelector(".peak"),
      db: row.querySelector(".db"),
    });
  }
  const unused = outputs.filter((o) => !o.enabled).map((o) => o.number);
  els.unused.textContent = unused.length ? `Not in use: output${unused.length > 1 ? "s" : ""} ${unused.join(", ")}` : "";
}

function showLevels({ levels, peaks, clipping }) {
  for (const [number, el] of rows) {
    const i = number - 1;
    el.level.style.width = percent(levels[i]);
    el.peak.style.left = `calc(${percent(peaks[i])} - 1px)`;
    el.db.textContent = levels[i] <= SILENCE_DB ? "silent" : `${levels[i]} dB`;
    el.row.classList.toggle("clipping", clipping[i]);
  }
}

function connect() {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  socket = new WebSocket(`${scheme}://${location.host}/ws`);

  socket.addEventListener("open", () => {
    retryDelay = 1000;
  });

  socket.addEventListener("message", (event) => {
    const message = JSON.parse(event.data);
    if (message.type === "outputs") showOutputs(message.outputs);
    else if (message.type === "levels") showLevels(message);
    else if (message.type === "status") showStatus(message.meters);
  });

  socket.addEventListener("close", () => {
    showStatus("offline");
    setTimeout(connect, retryDelay);
    retryDelay = Math.min(retryDelay * 2, 10000);
  });
}

els.reset.addEventListener("click", () => {
  if (socket?.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: "reset_peaks" }));
});

connect();
