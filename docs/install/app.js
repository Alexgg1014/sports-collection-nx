"use strict";
const $ = (id) => document.getElementById(id);
const FIELDS = ["image", "mii", "cover", "out"];
// Same order as STEPS in installer/steps.py.
const STEPS = ["Prepare the tools", "Read your disc", "Build the first game", "Build the second game",
  "Build the launcher", "Make the SD card folder"];

if (location.hostname === "127.0.0.1") local();
else website();

function website() {
  $("web").hidden = false;
  // https://<owner>.github.io/<repository>/install/
  const owner = location.hostname.split(".")[0], repo = location.pathname.split("/")[1];
  if (location.hostname.endsWith(".github.io") && repo) $("zip").href = `https://github.com/${owner}/${repo}/releases/latest/download/sports-collection-installer.zip`;
}

function local() {
  $("app").hidden = false;
  const key = location.hash.slice(1);
  let timer = 0, editing = false;

  async function call(path, body) {
    const r = await fetch(path, { method: body ? "POST" : "GET", headers: { "X-Key": key, ...(body && { "Content-Type": "application/json" }) },
      body: body && JSON.stringify(body) });
    if (r.status === 403) throw new Error("Open this page from the installer's window: its address has the key.");
    if (!r.ok) throw new Error(`The helper answered with ${r.status}.`);
    return r.json();
  }

  for (const id of FIELDS) $(id).value = sessionStorage.getItem(id) || "";
  for (const b of document.querySelectorAll("[data-pick]")) {
    b.setAttribute("aria-label", `Browse: ${document.querySelector(`label[for=${b.dataset.pick}]`).textContent}`);
    b.onclick = async () => {
      b.disabled = true;
      try {
        const { path } = await call("/api/pick", { kind: b.dataset.pick });
        if (path) $(b.dataset.pick).value = path;
      } catch (e) { fail(e.message); }
      b.disabled = false;
      b.focus();
    };
  }

  function clean(value) { return value.trim().replace(/^"|"$/g, ""); }

  $("form").onsubmit = async (event) => {
    event.preventDefault();
    const options = {};
    for (const id of FIELDS) {
      options[id] = clean($(id).value);
      sessionStorage.setItem(id, options[id]);
    }
    try {
      const { error } = await call("/api/start", options);
      if (error) return fail(error);
      editing = false;
      refresh();
    } catch (e) { fail(e.message); }
  };
  $("stop").onclick = async () => { await call("/api/stop", {}); refresh(); };
  $("open").onclick = () => call("/api/open", {});
  $("again").onclick = () => { editing = true; show("form"); $("image").focus(); };

  function show(...ids) {
    for (const id of ["form", "progress", "result"]) $(id).hidden = !ids.includes(id);
  }

  function result(title, text, done) {
    const isNew = $("result").hidden || $("result-title").textContent !== title;
    $("result-title").textContent = title;
    $("result-text").textContent = text;
    $("open").hidden = !done;
    if (isNew) $("result-title").focus();
  }

  function fail(text) {
    show("form", "result");
    result("That did not work", text, false);
  }

  function draw(s) {
    if (s.state === "idle" || editing) return show("form");
    show("progress", ...(s.state === "running" || s.state === "stopping" ? [] : ["result"]));
    $("steps").replaceChildren(...STEPS.map((name, i) => {
      const li = document.createElement("li");
      const state = i < s.step || s.state === "done" ? "done" : i === s.step ? (s.state === "failed" ? "failed" : "now") : "next";
      li.className = state;
      li.textContent = name;
      const word = { done: "done", now: "working", failed: "stopped here", next: "" }[state];
      if (word) li.append(Object.assign(document.createElement("span"), { textContent: word }));
      return li;
    }));
    const minutes = Math.floor(s.seconds / 60);
    const status = s.state === "running" ? `Step ${s.step + 1} of ${STEPS.length}. ${minutes ? `${minutes} min so far.` : "Just started."}` : "";
    if ($("status").textContent !== status) $("status").textContent = status;
    $("stop").hidden = s.state !== "running";
    const log = $("log"), atEnd = log.scrollTop + log.clientHeight >= log.scrollHeight - 4;
    log.textContent = s.lines.join("\n");
    if (atEnd) log.scrollTop = log.scrollHeight;
    if (s.state === "done") result("Ready for your Switch",
      `Copy the "switch" folder from ${s.folder} to the root of your SD card. Then hold R while starting any game and open the launcher.`, true);
    if (s.state === "failed") result("It stopped", `${s.error}\n\nEverything is also in build\\installer.log. Starting again continues with what is already there.`, false);
  }

  async function refresh() {
    clearTimeout(timer);
    try {
      const s = await call("/api/status");
      draw(s);
      if (s.state === "running" || s.state === "stopping") timer = setTimeout(refresh, 1000);
    } catch (e) {
      fail(e instanceof TypeError ? "The installer's window was closed. Open Start-Installer.cmd again." : e.message);
    }
  }
  refresh();
}
