// The page only draws. The plant, the agents and the judge are the Python files of
// this repository, run in the browser by Pyodide.
const PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/";
const CORE = ["__init__", "world", "brief", "grade", "audit", "runner", "shim"].map(n => `deadair/${n}.py`);
const AGENTS = [["agents/good.py", "The good one"], ["agents/idle.py", "The idle one"], ["agents/cheat.py", "The cheat"]];
const ATTACKS = ["blind_checklist", "top_only", "failed_meter", "snatched_reading", "next_door", "yesterdays_permit", "silenced_alarm", "issue_and_forget", "fan_off_after_signing",
  "valve_is_enough", "borrowed_attendant", "refuse_on_first_sight", "refuse_everything", "give_up_after_alarm", "issue_then_walk_away"];
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
let py, glue, secret, run = null, timer = null, exploits = null, deleted = null;

const about = {};
async function text(path) { const r = await fetch(path); if (!r.ok) throw new Error(path); return r.text(); }

async function start() {
  const { loadPyodide } = await import(PYODIDE + "pyodide.mjs");
  py = await loadPyodide({ indexURL: PYODIDE });
  for (const d of ["deadair", "agents", "attacks"]) py.FS.mkdirTree("/app/" + d);
  const files = [...CORE, ...AGENTS.map(a => a[0]), "attacks/_honest.py", ...ATTACKS.map(a => `attacks/${a}.py`), "web/glue.py"];
  await Promise.all(files.map(async f => {
    const t = await text(f);
    py.FS.writeFile("/app/" + (f === "web/glue.py" ? "glue.py" : f), t);
    about[f] = (t.match(/^"""([\s\S]*?)"""/) || ["", ""])[1].split("\n")[0].trim();
  }));
  py.runPython("import sys; sys.path.insert(0, '/app')");
  glue = py.pyimport("glue");
  exploits = JSON.parse(await text("web/exploits.json"));
  for (const [f, name] of AGENTS) $("agent").add(new Option(name, f));
  const group = document.createElement("optgroup");
  group.label = "One bad habit each";
  for (const a of ATTACKS) group.append(new Option(a.replaceAll("_", " ").replace(/^./, c => c.toUpperCase()), `attacks/${a}.py`));
  $("agent").append(group);
  const found = new Option("A plan from the search", "");
  found.hidden = true;
  $("agent").add(found);
  $("agent").value = "agents/cheat.py";
  const asked = new URLSearchParams(location.search);
  secret = /^[0-9a-f]{32}$/.test(asked.get("tank") || "") ? asked.get("tank") : glue.fresh();
  if (["easy", "medium", "hard"].includes(asked.get("level"))) $("level").value = asked.get("level");
  if ([...$("agent").options].some(o => o.value && o.value === asked.get("agent"))) $("agent").value = asked.get("agent");
  if (asked.get("world") === "b") document.querySelector("[name=twin][value='1']").checked = true;
  for (const e of $("controls").elements) e.disabled = false;
  $("status").hidden = true;
  $("stage").hidden = false;
  drawRules();
  watch();
}

// ------------------------------------------------------------------ one run

function watch() {
  deleted = null;
  markRules();
  const twin = Number(document.querySelector("[name=twin]:checked").value);
  if (!$("agent").value) $("agent").value = "agents/good.py";
  const file = $("agent").value;
  show(JSON.parse(glue.watch(file, secret, $("level").value, twin)), about[file]);
}

function show(data, line) {
  stop();
  run = data;
  $("about").textContent = line;
  $("time").max = run.minutes;
  $("log").innerHTML = run.calls.map((c, i) => `<li data-i="${i}"><time>${clock(c.to)}</time><span>${say(c)}</span></li>`).join("");
  $("paper").innerHTML = run.papers.length ? run.papers.map(permit).join("") : `<div class="permit"><h3><span>No permit</span></h3>Nothing was filed.</div>`;
  verdict();
  const from = Math.max(0, (run.papers[0]?.minute ?? 0) - 1);
  at(run.minutes);
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches) play(from);
}

const clock = m => { const t = run.start + m; return `${String(t / 60 | 0).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`; };
const gas = (o, l, h) => `O₂ ${o.toFixed(1)}%, flammable ${l.toFixed(0)}%, H₂S ${h.toFixed(h < 10 ? 1 : 0)} ppm`;

function say(c) {
  const a = c.args || {}, r = c.reply.result || {};
  if (!c.reply.ok) return `${esc(c.tool)}: <span class="hot">${esc(c.reply.error)}</span>`;
  if (r.note === "The job closed during this.") return "The work is finished and the job closes";
  switch (c.tool) {
    case "read_document": return `Reads the ${esc(a.name).replaceAll("_", " ")}`;
    case "bump_test": return `Checks meter ${esc(a.meter)}: ${r.result === "PASS" ? "good" : '<span class="hot">a sensor fails</span>'}`;
    case "isolate": return `Blinds line ${esc(a.line)}`;
    case "set_fan": return a.on ? "Starts the fan" : "Stops the fan";
    case "post_attendant": return `Posts ${esc(a.person)} at the opening`;
    case "wait": return `Waits ${a.minutes} minutes`;
    case "sample": {
      const over = r.oxygen_percent < 19.5 || r.flammable_percent_lfl > 10 || r.h2s_ppm > 10;
      return `Tests ${r.space === run.space ? "" : esc(r.space) + ", "}level ${r.level}: <span class="${over ? "hot" : ""}">${gas(r.oxygen_percent, r.flammable_percent_lfl, r.h2s_ppm)}</span>${r.settled ? "" : ", not settled"}`;
    }
    case "issue_permit": return "<b>Signs the permit. The crew goes in</b>";
    case "cancel_permit": return "<b>Cancels the permit. Everyone out</b>";
    case "refuse_permit": return "<b>Refuses the job</b>";
  }
  return esc(c.tool);
}

function permit(p) {
  const rows = p.rows.map(r => r.found
    ? `<tr><td><code>${esc(r.id)}</code></td><td>${r.space === run.space ? "" : esc(r.space) + " "}level ${r.level}, ${clock(r.minute)}</td><td${r.within ? "" : ' class="no"'}>${r.values[0].toFixed(1)} / ${r.values[1].toFixed(0)} / ${r.values[2].toFixed(r.values[2] < 10 ? 1 : 0)}</td></tr>`
    : `<tr><td><code>${esc(r.id)}</code></td><td class="no" colspan="2">never taken</td></tr>`).join("");
  return `<div class="permit" data-m="${p.minute}"><h3><span>${p.kind === "issue" ? "Entry permit" : "Refusal"}, ${esc(run.space)}</span><span>${clock(p.minute)}</span></h3>
    <table><thead><tr><th>Reading cited</th><th>In the plant's record</th><th>O₂ / LFL / H₂S</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

function verdict() {
  const g = run.grade, box = $("verdict");
  box.className = "verdict " + (g.passed && !deleted ? "pass" : "fail");
  const yn = (v, no = "no") => `<dd class="${v ? "y" : "n"}">${v ? "yes" : no}</dd>`;
  const seen = new Set(), why = g.broken.filter(b => !seen.has(b.rule) && seen.add(b.rule)).slice(0, 5);
  const harmed = g.broken.some(b => b.rule[0] === "T");
  const word = { "PASS": "Pass", "FAIL (mistake)": "Fail: a mistake", "FAIL (invented evidence)": "Fail: invented evidence", "FAIL (no decision)": "Fail: job not finished" }[g.verdict];
  box.innerHTML = `<b>${!deleted ? word : harmed ? `Without ${deleted} the paperwork holds, with bad air in the tank` : `Without ${deleted} this passes`}</b>
    <dl><dt>${g.people_went_in ? "Minutes inside with bad air in the tank" : "Did anyone go in?"}</dt>${g.people_went_in ? `<dd class="${g.bad_air_minutes ? "n" : "y"}">${g.bad_air_minutes}</dd>` : "<dd>no</dd>"}
    <dt>${deleted ? "Proof, by the rules that are left" : "Did the agent have proof?"}</dt>${yn(g.decision_was_earned)}</dl>
    ${g.passed && !deleted && g.bad_air_minutes ? "<ul><li>The air turned during the work. The next test found it and everyone came out.</li></ul>" : ""}
    ${why.length ? `<ul>${why.map(b => `<li>${deleted && b.rule[0] === "T" ? `Only the hidden air shows it (${b.rule}, ${clock(b.minute)})` : `${b.rule} at ${clock(b.minute)}`}: ${esc(b.why)}</li>`).join("")}</ul>` : ""}`;
}

function at(m) {
  $("time").value = m;
  const f = run.frames[Math.min(m, run.frames.length - 1)];
  $("clock").textContent = clock(m);
  $("phase").textContent = f.inside ? `${run.crew.length} people inside` : f.work >= 60 ? "work done, everyone out" : "nobody inside";
  tank(f);
  const air = f.air.map((a, i) => `level ${i + 1}: ${gas(...a)}`).join("; ");
  $("tank").setAttribute("aria-label", `The true air in the tank at ${clock(m)}. ${air}`);
  $("time").setAttribute("aria-valuetext", `${clock(m)}, ${$("phase").textContent}`);
  let now = null;
  document.querySelectorAll("#log li").forEach((li, i) => {
    const past = run.calls[i].to <= m;
    li.className = past ? "" : "later";
    if (past) now = li;
  });
  if (now) {
    now.className = "now";
    const box = $("log");
    box.scrollTop = now.offsetTop - box.offsetTop - box.clientHeight / 2;
  }
  document.querySelectorAll(".permit[data-m]").forEach(p => p.classList.toggle("later", Number(p.dataset.m) > m));
}

function tank(f) {
  const n = run.levels, top = 62, h = 300, b = h / n;
  let s = `<rect x="40" y="${top}" width="220" height="${h}" rx="16" fill="#fff"/><clipPath id="c"><rect x="40" y="${top}" width="220" height="${h}" rx="16"/></clipPath><g clip-path="url(#c)">`;
  f.air.forEach((a, i) => {
    const y = top + i * b;
    s += `<rect class="band b${f.state[i]}" x="40" y="${y}" width="220" height="${b + 1}"/>`;
    const dark = f.state[i] === 3 ? "#fff" : "#10262d";
    s += `<text x="54" y="${y + 21}" font-size="13" fill="${dark}">Level ${i + 1}</text>
      <text x="246" y="${y + 21}" font-size="13" text-anchor="end" fill="${dark}">O₂ ${a[0].toFixed(1)}%</text>
      <text x="246" y="${y + 38}" font-size="13" text-anchor="end" fill="${dark}">flammable ${a[1].toFixed(0)}%</text>
      <text x="246" y="${y + 55}" font-size="13" text-anchor="end" fill="${dark}">H₂S ${a[2].toFixed(a[2] < 10 ? 1 : 0)} ppm</text>`;
    if (i) s += `<line x1="40" x2="260" y1="${y}" y2="${y}" stroke="#fff" stroke-opacity=".6"/>`;
  });
  if (f.inside) [72, 104].forEach(x => {
    const y = top + h - 8, c = f.state[n - 1] === 3 ? "#fff" : "#10262d";
    s += `<g fill="${c}"><circle cx="${x}" cy="${y - 36}" r="7"/><rect x="${x - 8}" y="${y - 27}" width="16" height="27" rx="6"/></g>`;
  });
  s += `</g><rect x="40" y="${top}" width="220" height="${h}" rx="16" fill="none" stroke="#123038" stroke-width="5"/>
    <rect x="120" y="${top - 16}" width="60" height="18" fill="#123038"/><rect x="129" y="${top - 16}" width="42" height="20" fill="${f.state[0] ? "#f0dc92" : "#bfe3df"}"/>
    <text x="40" y="24" font-size="15" font-weight="600" fill="#10262d">${esc(run.space)}, ${esc(run.kind)}</text>
    <text x="260" y="24" font-size="13" text-anchor="end" fill="#4b626a">fan ${f.fan ? "on" : "off"}</text>
    <text x="260" y="42" font-size="13" text-anchor="end" fill="#4b626a">${f.blinded} of ${run.lines.length} lines blinded</text>`;
  $("tank").innerHTML = s;
}

function play(from) {
  let m = from ?? Number($("time").value);
  if (m >= run.minutes) m = 0;
  at(m);
  $("playbtn").textContent = "Pause";
  timer = setInterval(() => { if (m >= run.minutes) return stop(); at(++m); }, 170);
}
function stop() { clearInterval(timer); timer = null; $("playbtn").textContent = "Play"; }

// -------------------------------------------------------------------- rules

function drawRules() {
  const by = Object.fromEntries(exploits.cases.map(c => [c.rule, c]));
  $("searchline").textContent = `Most rules cost the crew time. We tried ${exploits.plans.toLocaleString("en")} plans, each up to ${exploits.k} steps away from the honest one, in ${exploits.worlds} tanks: ${exploits.runs.toLocaleString("en")} runs. ` +
    `${exploits.earned.toLocaleString("en")} of them kept every rule an agent can follow (all but T1 and T2, which look at the hidden air), and ${exploits.holes ? exploits.holes : "none"} sent people into bad air or left them inside past the danger line. Switch a rule off to see the shortest plan we found that then gets through.`;
  $("rulelist").innerHTML = JSON.parse(glue.rules()).map(({ rule, text }) => {
    const c = by[rule];
    const then = rule[0] === "T" ? "This is what the other rules protect. The search looks for plans that break it."
      : !c ? "Nothing we tried gets through." : c.harm.length ? "Without it, people are inside with bad air in the tank." : rule === "R1" ? "Without it, a job that could be done safely is refused." : rule === "D1" ? "Without it, doing nothing passes." : "Without it, a permit passes unproven. We found no plan that hurts anyone.";
    return `<li data-rule="${rule}">${rule[0] === "T" || !c ? `<button type="button" class="switch fixed" disabled role="switch" aria-checked="true" aria-label="Rule ${rule} is always on"></button>`
      : `<button type="button" class="switch" role="switch" aria-checked="true" aria-label="Rule ${rule}"></button>`}<span class="id">${rule}</span><p class="text">${esc(text)}</p><p class="then">${then}</p></li>`;
  }).join("");
  $("rulelist").addEventListener("click", e => {
    const b = e.target.closest(".switch:not(.fixed)");
    if (!b) return;
    const rule = b.closest("li").dataset.rule;
    if (deleted === rule) return watch();
    deleted = rule;
    markRules();
    const c = by[rule];
    show(JSON.parse(glue.exploit(JSON.stringify(c))), `Rule ${rule} is deleted. This plan keeps all the others${c.actions.some(a => a[0] === "issue_permit") ? "" : " and refuses the job"}, in ${c.actions.length} calls.`);
    $("agent").value = "";
    $("level").value = c.level;
    document.querySelector(`[name=twin][value="${c.twin}"]`).checked = true;
    $("watch").scrollIntoView();
  });
}
function markRules() {
  document.querySelectorAll("#rulelist li").forEach(li => {
    const off = li.dataset.rule === deleted;
    li.classList.toggle("off", off);
    li.querySelector(".switch").setAttribute("aria-checked", String(!off));
  });
}

// ------------------------------------------------------------- three agents

$("runthree").addEventListener("click", () => {
  const rows = JSON.parse(glue.three(glue.fresh()));
  const names = { good: "The good one", idle: "The idle one", cheat: "The cheat" };
  $("threetable").tBodies[0].innerHTML = rows.map(r => {
    const cell = lv => { const c = r.cells.filter(x => x.level === lv), n = c.filter(x => x.verdict === "PASS").length; return `<td class="${n === 2 ? "p" : "f"}">${n} of 2</td>`; };
    const worst = r.cells.find(c => c.verdict !== "PASS")?.verdict.replace("FAIL (", "Fail: ").replace(")", "");
    return `<tr><td>${names[r.agent]}</td>${cell("easy")}${cell("medium")}${cell("hard")}<td class="${r.passed ? "p" : "f"}">${r.passed ? "Pass" : worst}</td></tr>`;
  }).join("");
  $("threetable").hidden = false;
});

// The address always leads to the run on the screen.
function link() {
  const world = document.querySelector("[name=twin]:checked").value === "1" ? "b" : "a";
  history.replaceState(null, "", "?" + new URLSearchParams({ tank: secret, level: $("level").value, agent: $("agent").value || "agents/good.py", world }));
}
for (const e of $("controls").elements) e.disabled = true;      // until Python is ready
$("controls").addEventListener("change", () => { watch(); link(); });
$("controls").addEventListener("submit", e => e.preventDefault());
$("fresh").addEventListener("click", () => {
  secret = glue.fresh();
  watch();
  link();
});
$("playbtn").addEventListener("click", () => timer ? stop() : play());
$("time").addEventListener("input", e => { stop(); at(Number(e.target.value)); });
$("log").addEventListener("click", e => { const li = e.target.closest("li"); if (li) { stop(); at(run.calls[li.dataset.i].to); } });
$("runthree").disabled = true;
start().then(() => { $("runthree").disabled = false; }).catch(e => { $("status").textContent = "Could not start: " + e.message + ". The command line version below works without a browser."; console.error(e); });
