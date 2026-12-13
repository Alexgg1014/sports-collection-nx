import { build, checkDisc, compilers } from "./lib/build.js";
import { Stop } from "./lib/disc.js";
import { FolderOutput, ZipOutput } from "./lib/files.js";
import { Zip } from "./lib/zip.js";

const $ = (id) => document.getElementById(id);
const FOLDERS = "showDirectoryPicker" in window;
let picked = null;
let stop = null, started = 0, saved = "";

const missing = !("DecompressionStream" in window) || !("OffscreenCanvas" in window) || !navigator.storage?.getDirectory || !crypto.subtle;
if (missing || /Android|iPhone|iPad|Mobile/.test(navigator.userAgent)) {
  $("unfit").textContent = missing ? "This browser is too old for the installer. Use a current Chrome or Edge." : "Phones and tablets do not have enough memory for this. Open the page on a computer.";
  $("unfit").hidden = false;
  $("start").disabled = missing;
}
$("where").textContent = FOLDERS ? "Next you pick where the finished folder goes: any folder on this computer, or the SD card." : "You get one .zip with the finished folder.";

function note(id, text, bad) {
  $(id).textContent = text;
  $(id).classList.toggle("bad", !!bad);
}
function problem(e) {
  if (!(e instanceof Stop)) console.error(e);
  return e.name === "NotReadableError" ? "The browser could not read that file. If it moved or changed, pick it again."
    : e.name === "QuotaExceededError" ? "There is not enough free space. The games need about 1.5 GB." : String(e.message || e);
}

// The image is looked at as soon as it is picked, so a wrong one is known before the build.
let turn = 0;
$("image").onchange = async () => {
  const mine = ++turn, file = $("image").files[0];
  picked = null;
  if (!file) return note("image-note", "");
  note("image-note", "Checking...");
  picked = checkDisc(file);
  try { await picked; if (mine === turn) note("image-note", "Both games are on this disc."); } catch (e) { if (mine === turn) note("image-note", problem(e), true); }
};
if ($("image").files.length) $("image").onchange();

const show = (...ids) => { for (const id of ["form", "progress", "result"]) $(id).hidden = !ids.includes(id); };
const lines = [];
function log(line) {
  lines.push(line);
  if (lines.length > 3000) lines.splice(0, 500);
  const box = $("log"), atEnd = box.scrollTop + box.clientHeight >= box.scrollHeight - 4;
  box.textContent = lines.join("\n");
  if (atEnd) box.scrollTop = box.scrollHeight;
}

function draw(s) {
  const rows = [["Load the tools", s.load], ["Copy the game files", s.files]];
  for (const [i, name] of ["Wii Sports", "Wii Sports Resort"].entries()) {
    const g = s.games[i];
    rows.push([`${name}: translate the code`, g.translate], [`${name}: compile`, g.compile], [`${name}: finish`, g.link]);
  }
  $("steps").replaceChildren(...rows.map(([name, part]) => {
    const li = document.createElement("li"), percent = Math.min(99, Math.floor(part * 100));
    li.className = part >= 1 ? "done" : part > 0 ? "now" : "next";
    li.textContent = name;
    if (part > 0) li.append(Object.assign(document.createElement("span"), { textContent: part >= 1 ? "done" : `${percent}%` }));
    return li;
  }));
}
function clock() {
  const minutes = Math.floor((performance.now() - started) / 60000), text = minutes ? `${minutes} min so far.` : "Just started.";
  if ($("status").textContent !== text) $("status").textContent = text;
}

function result(title, text, file) {
  show("result");
  $("result-title").textContent = title;
  $("result-text").textContent = text;
  if (saved) URL.revokeObjectURL(saved);
  saved = file ? URL.createObjectURL(file) : "";
  $("save").hidden = !file;
  if (file) { $("save").href = saved; $("save").download = "sports-collection-nx.zip"; }
  $("result-title").focus();
}

const leaving = (e) => e.preventDefault();

// The build itself, apart from how the files were picked.
export async function start({ disc, cover, output, size }) {
  stop = new AbortController();
  started = performance.now();
  lines.length = 0;
  show("progress");
  $("details").hidden = false;
  const timer = setInterval(clock, 1000);
  clock();
  const awake = await navigator.wakeLock?.request("screen").catch(() => null);
  addEventListener("beforeunload", leaving);
  try {
    const file = await build({ disc, cover, output, size, report: draw, log, signal: stop.signal });
    const minutes = Math.max(1, Math.round((performance.now() - started) / 60000));
    log(`Finished in ${minutes} min.`);
    result("Ready for your Switch", (file ? "Save the .zip and unpack it, then copy" : "Copy") + ' the "switch" folder to the root of your SD card. If you picked the SD card itself, it is already there.\n\n'
      + "Then hold R while starting any installed game and open Sports Collection Launcher. Each game takes a few extra seconds the first time.", file);
    return true;
  } catch (e) {
    const text = problem(e);
    log(text);
    result(text === "Stopped." ? "Stopped" : "That did not work", text === "Stopped." ? "The folder you picked may have unfinished files in it." : text, null);
    return false;
  } finally {
    clearInterval(timer);
    removeEventListener("beforeunload", leaving);
    awake?.release();
  }
}

$("form").onsubmit = async (event) => {
  event.preventDefault();
  $("start").disabled = true;
  try {
    // First the folder: the browser only lets a page ask for one right after a click.
    const folder = FOLDERS ? await window.showDirectoryPicker({ id: "sports-collection", mode: "readwrite" }) : null;
    const disc = await picked;
    const output = folder ? new FolderOutput(folder) : await ZipOutput.create(Zip);
    await start({ disc, cover: $("cover").files[0], output, size: compilers() });
  } catch (e) {
    if (e.name !== "AbortError") { result("That did not work", problem(e), null); }
  } finally { $("start").disabled = missing; }
};
$("stop").onclick = () => stop.abort();
$("again").onclick = () => { show("form"); $("image").focus(); };
