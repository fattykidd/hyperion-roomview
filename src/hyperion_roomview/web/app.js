"use strict";

// The room view page. It follows the server's WebSocket: "outputs" says what is on each output and where
// it is drawn, "levels" brings each meter reading (about 10 a second), "status" says how the meters are doing.

const FLOOR_DB = -60;
const SILENCE_DB = -96;
const VIEW_KEY = "roomview.view";

const statusText = {
  connecting: "Connecting to the Hyperion…",
  live: "Meters live",
  lost: "Hyperion not answering, retrying…",
  stopped: "Meters stopped",
  offline: "Room view server not reachable, retrying…",
};

const els = {
  status: document.getElementById("status"),
  room: document.getElementById("room"),
  unplaced: document.getElementById("unplaced"),
  outputs: document.getElementById("outputs"),
  unused: document.getElementById("unused"),
  reset: document.getElementById("reset-peaks"),
  viewMeters: document.getElementById("view-meters"),
  viewGlow: document.getElementById("view-glow"),
  speakerTemplate: document.getElementById("speaker-template"),
  outputTemplate: document.getElementById("output-template"),
};

let socket = null;
let retryDelay = 1000;
let speakers = new Map(); // output number -> its marker in the room
let rows = new Map(); // output number -> its row in the list

// ------------------------------------------------------------------ helpers

/** How far up the scale a level is, 0 at the floor to 1 at full scale. */
function share(db) {
  return (Math.max(FLOOR_DB, Math.min(0, db)) - FLOOR_DB) / -FLOOR_DB;
}

function percent(db) {
  return `${(share(db) * 100).toFixed(1)}%`;
}

function dbText(db) {
  return db <= SILENCE_DB ? "silent" : `${db} dB`;
}

/** The glow of one light: dark when quiet, brighter and wider as the level rises. */
function glow(db) {
  const g = share(db);
  const a = (0.1 + 0.9 * g ** 1.6).toFixed(2);
  return {
    background: `radial-gradient(circle, rgb(168 206 255 / ${a}) 0%, rgb(47 127 234 / ${a}) 55%, rgb(20 60 130 / ${a}) 100%)`,
    boxShadow: `0 0 ${Math.round(4 + 36 * g)}px ${Math.round(1 + 10 * g)}px rgb(47 127 234 / ${a})`,
  };
}

function readStoredView() {
  try {
    return localStorage.getItem(VIEW_KEY) === "glow" ? "glow" : "meters";
  } catch {
    return "meters";
  }
}

function storeView(view) {
  try {
    localStorage.setItem(VIEW_KEY, view);
  } catch {
    // storage unavailable: the choice just isn't remembered
  }
}

// ------------------------------------------------------------------ drawing

function showStatus(status) {
  els.status.textContent = statusText[status] ?? status;
  const tone = status === "live" ? "live" : status === "lost" || status === "offline" ? "lost" : "";
  els.status.className = `pill ${tone}`;
}

function showView(view) {
  els.room.classList.toggle("glow", view === "glow");
  els.room.classList.toggle("meters", view !== "glow");
  els.viewMeters.setAttribute("aria-pressed", String(view !== "glow"));
  els.viewGlow.setAttribute("aria-pressed", String(view === "glow"));
}

function showOutputs(outputs) {
  for (const { marker } of speakers.values()) marker.remove();
  speakers = new Map();
  els.outputs.replaceChildren();
  rows = new Map();

  const inUse = outputs.filter((o) => o.enabled);
  for (const output of inUse) {
    const row = els.outputTemplate.content.firstElementChild.cloneNode(true);
    row.querySelector(".number").textContent = output.number;
    row.querySelector(".name").textContent = output.name;
    row.title = `${output.name} · ${output.type}`;
    els.outputs.append(row);
    rows.set(output.number, {
      row,
      level: row.querySelector(".level"),
      peak: row.querySelector(".peak"),
      db: row.querySelector(".db"),
    });

    const place = output.place;
    if (!place) continue;
    const marker = els.speakerTemplate.content.firstElementChild.cloneNode(true);
    marker.style.left = `${place.x}%`;
    marker.style.top = `${place.y}%`;
    marker.classList.toggle("overhead", place.overhead);
    marker.classList.toggle("sub", place.sub);
    marker.title = `${output.name} · output ${output.number}`;
    marker.querySelector(".label").textContent = place.label;
    marker.querySelector(".orb-label").textContent = place.label;
    els.room.append(marker);
    speakers.set(output.number, {
      marker,
      level: marker.querySelector(".level"),
      peak: marker.querySelector(".peak"),
      db: marker.querySelector(".db"),
      orb: marker.querySelector(".orb"),
    });
  }

  const unplaced = inUse.filter((o) => !o.place);
  els.unplaced.textContent = unplaced.length
    ? `Not drawn in the room yet (speaker type unknown to this version): ${unplaced
        .map((o) => `output ${o.number} ${o.name} (${o.type})`)
        .join(", ")}. Their meters are in the list.`
    : "";

  const unused = outputs.filter((o) => !o.enabled).map((o) => o.number);
  els.unused.textContent = unused.length ? `Not in use: output${unused.length > 1 ? "s" : ""} ${unused.join(", ")}` : "";
}

function showLevels({ levels, peaks, clipping }) {
  for (const [number, el] of rows) {
    const i = number - 1;
    el.level.style.width = percent(levels[i]);
    el.peak.style.left = `calc(${percent(peaks[i])} - 1px)`;
    el.db.textContent = dbText(levels[i]);
    el.row.classList.toggle("clipping", clipping[i]);
  }
  for (const [number, el] of speakers) {
    const i = number - 1;
    el.level.style.width = percent(levels[i]);
    el.peak.style.left = `calc(${percent(peaks[i])} - 1px)`;
    el.db.textContent = dbText(levels[i]);
    const light = glow(levels[i]);
    el.orb.style.background = light.background;
    el.orb.style.boxShadow = light.boxShadow;
    el.marker.classList.toggle("clipping", clipping[i]);
  }
}

// ------------------------------------------------------------------ the connection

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

for (const [button, view] of [
  [els.viewMeters, "meters"],
  [els.viewGlow, "glow"],
]) {
  button.addEventListener("click", () => {
    showView(view);
    storeView(view);
  });
}

showView(readStoredView());
connect();
