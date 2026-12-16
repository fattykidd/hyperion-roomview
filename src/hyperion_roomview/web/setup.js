"use strict";

// The setup page: how each output is placed in the room. "By type" follows the Hyperion; "Mapped" lets each
// output be drawn at a chosen spot, starting from its type. Saving updates every open room view.

const KIND_GROUPS = [
  ["bed", "Front, sides and back"],
  ["height", "Overhead"],
  ["sub", "Subwoofers"],
  ["transducer", "Tactile transducers"],
];

const help = {
  type:
    "Each output is placed from the type and role the Hyperion reports for it, whatever output it is wired to. " +
    "Nothing to set up, and it follows the Hyperion if you change your layout. Several subs are numbered in output order.",
  mapped:
    "Choose where each output is drawn. Automatic follows the type, so only change the ones that are wrong. " +
    "Your choices stay as they are if the Hyperion's names change.",
};

const $ = (id) => document.getElementById(id);
const els = {
  connection: $("connection"),
  host: $("host"),
  modeType: $("mode-type"),
  modeMapped: $("mode-mapped"),
  modeHelp: $("mode-help"),
  rows: $("rows"),
  showUnused: $("show-unused"),
  save: $("save"),
  saveStatus: $("save-status"),
};

let spots = new Map(); // key -> spot
let outputs = [];
let saved = { mode: "type", mapping: {} };
let mode = "type";
let mapping = {}; // output number (as text) -> spot key or "none"

function spotName(key) {
  if (key === "none") return "Not drawn";
  const spot = spots.get(key);
  return spot ? (spot.label === spot.name ? spot.name : `${spot.label} · ${spot.name}`) : key;
}

function cell(text, className) {
  const td = document.createElement("td");
  td.textContent = text;
  if (className) td.className = className;
  return td;
}

function autoCell(output) {
  const td = document.createElement("td");
  const wrap = document.createElement("span");
  wrap.className = "auto";
  const label = document.createElement("span");
  const chip = document.createElement("span");
  chip.className = "chip";
  if (!output.enabled) {
    label.className = "quiet";
    label.textContent = "Not in use on the Hyperion";
  } else if (output.auto) {
    label.textContent = spotName(output.auto);
    chip.textContent = "auto";
  } else {
    label.textContent = "Not drawn";
    chip.textContent = `type ${output.type} unknown, map it`;
    chip.classList.add("warn");
  }
  wrap.append(label);
  if (chip.textContent) wrap.append(chip);
  td.append(wrap);
  return td;
}

function mappedCell(output) {
  if (!output.enabled) return autoCell(output);
  const td = document.createElement("td");
  const select = document.createElement("select");
  select.setAttribute("aria-label", `Output ${output.number} drawn as`);

  const automatic = new Option(`Automatic · ${output.auto ? spotName(output.auto) : "not drawn"}`, "");
  select.append(automatic);
  for (const [kind, title] of KIND_GROUPS) {
    const group = document.createElement("optgroup");
    group.label = title;
    for (const spot of spots.values()) if (spot.kind === kind) group.append(new Option(spotName(spot.key), spot.key));
    select.append(group);
  }
  select.append(new Option("Not drawn", "none"));
  select.value = mapping[output.number] ?? "";

  select.addEventListener("change", () => {
    if (select.value) mapping[output.number] = select.value;
    else delete mapping[output.number];
    showDirty();
    td.parentElement.classList.toggle("changed", Boolean(select.value));
  });
  td.append(select);
  return td;
}

function render() {
  els.modeType.setAttribute("aria-pressed", String(mode === "type"));
  els.modeMapped.setAttribute("aria-pressed", String(mode === "mapped"));
  els.modeHelp.textContent = help[mode];

  const shown = outputs.filter((o) => o.enabled || els.showUnused.checked);
  els.rows.replaceChildren(
    ...shown.map((output) => {
      const tr = document.createElement("tr");
      tr.classList.toggle("unused", !output.enabled);
      tr.classList.toggle("changed", mode === "mapped" && output.enabled && Boolean(mapping[output.number]));
      const number = document.createElement("th");
      number.scope = "row";
      number.textContent = output.number;
      tr.append(
        number,
        cell(output.enabled ? output.name : "---"),
        cell(output.enabled ? output.type : "---", "code"),
        cell(output.role || "–", "quiet"),
        mode === "mapped" ? mappedCell(output) : autoCell(output),
      );
      return tr;
    }),
  );
  showDirty();
}

function isDirty() {
  return mode !== saved.mode || JSON.stringify(sorted(mapping)) !== JSON.stringify(sorted(saved.mapping));
}

function sorted(object) {
  return Object.fromEntries(Object.entries(object).sort(([a], [b]) => Number(a) - Number(b)));
}

function showDirty() {
  if (isDirty()) els.saveStatus.textContent = "Unsaved changes";
  else if (els.saveStatus.textContent === "Unsaved changes") els.saveStatus.textContent = "";
}

async function load() {
  const response = await fetch("/api/setup");
  const data = await response.json();
  spots = new Map(data.spots.map((spot) => [spot.key, spot]));
  outputs = data.outputs;
  saved = { mode: data.config.mode, mapping: { ...data.config.mapping } };
  mode = saved.mode;
  mapping = { ...saved.mapping };

  els.host.textContent = data.hyperion.host;
  const inUse = outputs.filter((o) => o.enabled).length;
  els.connection.textContent = data.hyperion.connected
    ? `Connected · ${inUse} of ${outputs.length} outputs in use`
    : "Not connected, retrying";
  els.connection.className = `pill ${data.hyperion.connected ? "live" : "lost"}`;
  render();
}

async function save() {
  els.save.disabled = true;
  els.saveStatus.textContent = "Saving…";
  try {
    const response = await fetch("/api/placement", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode, mapping }),
    });
    if (!response.ok) throw new Error(await response.text());
    const config = await response.json();
    saved = { mode: config.mode, mapping: { ...config.mapping } };
    els.saveStatus.textContent = "Saved. Every open room view has been updated.";
  } catch (error) {
    els.saveStatus.textContent = `Couldn't save: ${error.message}`;
  } finally {
    els.save.disabled = false;
  }
}

els.modeType.addEventListener("click", () => {
  mode = "type";
  render();
});
els.modeMapped.addEventListener("click", () => {
  mode = "mapped";
  render();
});
els.showUnused.addEventListener("change", render);
els.save.addEventListener("click", save);
window.addEventListener("beforeunload", (event) => {
  if (isDirty()) event.preventDefault();
});

load().catch((error) => {
  els.connection.textContent = "Room view server not reachable";
  els.connection.className = "pill lost";
  els.saveStatus.textContent = String(error);
});
