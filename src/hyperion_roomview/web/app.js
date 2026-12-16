"use strict";

// The room view page. It follows the server's WebSocket: "outputs" says what is on each output and where
// it is drawn, "levels" brings each meter reading (about 10 a second), "status" says how the meters are doing.
// Subs can be moved: "Move subs", drag them (or arrow keys), "Done" saves their spots for every page.

const FLOOR_DB = -60;
const SILENCE_DB = -96;
const VIEW_KEY = "roomview.view";
const EDGE = 4; // % of the room a sub is kept away from the walls
const KEY_STEP = 1; // % an arrow key moves a sub

const statusText = {
  connecting: "Connecting to the Hyperion…",
  live: "Meters live",
  lost: "Hyperion not answering, retrying…",
  stopped: "Meters stopped",
  offline: "Room view server not reachable, retrying…",
};

const hints = {
  normal: "Front of the room is at the top.",
  editing: "Drag each sub to where it stands. Arrow keys move a selected sub.",
};

const $ = (id) => document.getElementById(id);
const els = {
  status: $("status"),
  stage: $("stage"),
  room: $("room"),
  roomBar: document.querySelector(".room-bar"),
  hint: $("room-hint"),
  unplaced: $("unplaced"),
  transducers: $("transducers"),
  transducerList: $("transducer-list"),
  outputs: $("outputs"),
  unused: $("unused"),
  reset: $("reset-peaks"),
  viewMeters: $("view-meters"),
  viewGlow: $("view-glow"),
  subsMove: $("subs-move"),
  subsReset: $("subs-reset"),
  subsCancel: $("subs-cancel"),
  subsDone: $("subs-done"),
  editActions: $("edit-actions"),
  speakerTemplate: $("speaker-template"),
  outputTemplate: $("output-template"),
};

let socket = null;
let retryDelay = 1000;
let speakers = new Map(); // output number -> its marker
let rows = new Map(); // output number -> its row in the list
let latestOutputs = null;
let editing = null; // while moving subs: { moved: Map(output number -> [x, y]), pending: outputs that arrived meanwhile }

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

const clamp = (value) => Math.round(Math.min(100 - EDGE, Math.max(EDGE, value)) * 10) / 10;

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
  els.stage.classList.toggle("glow", view === "glow");
  els.viewMeters.setAttribute("aria-pressed", String(view !== "glow"));
  els.viewGlow.setAttribute("aria-pressed", String(view === "glow"));
}

/** One speaker's marker. A sub is a button, so it can be picked up and moved. */
function makeMarker(output, place) {
  const content = els.speakerTemplate.content.firstElementChild.cloneNode(true);
  let marker = content;
  if (place.kind === "sub") {
    marker = document.createElement("button");
    marker.type = "button";
    marker.disabled = true;
    marker.className = content.className;
    marker.append(...content.childNodes);
    marker.setAttribute("aria-label", `${place.label}, output ${output.number}`);
    addDragging(marker, output.number);
  }
  marker.classList.add(place.kind);
  marker.title = `${output.name} · output ${output.number}`;
  marker.querySelector(".label").textContent = place.label;
  marker.querySelector(".orb-label").textContent = place.label;
  if (place.kind !== "transducer") moveMarker(marker, place.x, place.y);
  return marker;
}

function moveMarker(marker, x, y) {
  marker.style.left = `${x}%`;
  marker.style.top = `${y}%`;
}

function showOutputs(outputs) {
  latestOutputs = outputs;
  if (editing) {
    editing.pending = outputs; // drawn when the subs are put down
    return;
  }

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

    if (!output.place) continue;
    const marker = makeMarker(output, output.place);
    (output.place.kind === "transducer" ? els.transducerList : els.room).append(marker);
    speakers.set(output.number, {
      marker,
      place: output.place,
      level: marker.querySelector(".level"),
      peak: marker.querySelector(".peak"),
      db: marker.querySelector(".db"),
      orb: marker.querySelector(".orb"),
    });
  }

  const subs = inUse.filter((o) => o.place?.kind === "sub").length;
  els.subsMove.hidden = subs === 0;
  els.transducers.hidden = !inUse.some((o) => o.place?.kind === "transducer");

  const unplaced = inUse.filter((o) => !o.place);
  els.unplaced.textContent = unplaced.length
    ? `Not drawn in the room: ${unplaced.map((o) => `output ${o.number} ${o.name} (${o.type})`).join(", ")}. ` +
      "Their meters are in the list; place them on the Setup page."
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

// ------------------------------------------------------------------ moving the subs

function subMarkers() {
  return [...speakers.entries()].filter(([, el]) => el.place.kind === "sub");
}

function startEditing() {
  editing = { moved: new Map(), pending: null };
  for (const [number, el] of subMarkers()) {
    el.marker.disabled = false;
    editing.moved.set(number, [el.place.x, el.place.y]);
  }
  setEditingLook(true);
  subMarkers()[0]?.[1].marker.focus();
}

function setEditingLook(on) {
  els.room.classList.toggle("editing", on);
  els.roomBar.classList.toggle("editing", on);
  els.hint.textContent = on ? hints.editing : hints.normal;
  els.editActions.hidden = !on;
  els.subsMove.hidden = on;
}

/** Put the subs down. ``kept``: they stay where they were moved to, else they go back to their saved spots. */
function finishEditing(kept = false) {
  const { moved, pending } = editing;
  editing = null;
  setEditingLook(false);
  for (const [number, el] of subMarkers()) {
    el.marker.disabled = true;
    if (kept) [el.place.x, el.place.y] = moved.get(number);
  }
  if (pending) showOutputs(pending);
  else if (!kept) showOutputs(latestOutputs);
}

async function saveSubs(positions) {
  els.subsDone.disabled = els.subsReset.disabled = true;
  try {
    const response = await fetch("/api/subs", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ positions }),
    });
    if (!response.ok) throw new Error(await response.text());
    finishEditing(Object.keys(positions).length > 0); // the server also sends every page the new spots
  } catch (error) {
    els.hint.textContent = `Couldn't save the sub positions: ${error.message}`;
  } finally {
    els.subsDone.disabled = els.subsReset.disabled = false;
  }
}

function placeSub(number, x, y) {
  const spot = [clamp(x), clamp(y)];
  editing.moved.set(number, spot);
  moveMarker(speakers.get(number).marker, ...spot);
}

function addDragging(marker, number) {
  marker.addEventListener("pointerdown", (event) => {
    if (!editing) return;
    marker.setPointerCapture(event.pointerId);
    marker.classList.add("dragging");
  });
  marker.addEventListener("pointermove", (event) => {
    if (!editing || !marker.hasPointerCapture(event.pointerId)) return;
    const room = els.room.getBoundingClientRect();
    placeSub(number, ((event.clientX - room.left) / room.width) * 100, ((event.clientY - room.top) / room.height) * 100);
  });
  const drop = () => marker.classList.remove("dragging");
  marker.addEventListener("pointerup", drop);
  marker.addEventListener("pointercancel", drop);
  marker.addEventListener("keydown", (event) => {
    if (!editing) return;
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
    if (!step) return;
    event.preventDefault();
    const [x, y] = editing.moved.get(number);
    placeSub(number, x + step[0] * KEY_STEP, y + step[1] * KEY_STEP);
  });
}

els.subsMove.addEventListener("click", startEditing);
els.subsCancel.addEventListener("click", () => finishEditing());
els.subsDone.addEventListener("click", () => saveSubs(Object.fromEntries(editing.moved)));
els.subsReset.addEventListener("click", () => saveSubs({}));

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
