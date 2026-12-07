/* Jasnolas voice receptionist: static demo.
   Everything shown comes from data/*.json, written by `cvr build-site`. No server, no external requests. */
(function () {
  "use strict";

  const D = {};
  const app = document.getElementById("app");
  const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ================= helpers ================= */

  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const arr = x => (Array.isArray(x) ? x : []);
  const obj = x => (x && typeof x === "object" && !Array.isArray(x) ? x : {});
  const isNum = v => typeof v === "number" && isFinite(v);
  const cap = s => (s ? s.charAt(0).toUpperCase() + s.slice(1) : "");
  const humanize = k => cap(String(k == null ? "" : k).replace(/_/g, " "));
  const spaced = v => Math.round(v).toLocaleString("en-US").replace(/,/g, " ");
  const num = v => (isNum(v) ? spaced(v) : "–");
  const pln = v => (isNum(v) ? `${spaced(v)} PLN` : "–");
  const oneDec = v => String(Number(v.toFixed(1)));
  const pctOf = v => (isNum(v) ? `${oneDec(v * 100)}%` : "–");
  const usd = v => {
    if (!isNum(v)) return "–";
    let s = v.toFixed(3);
    if (s.endsWith("0")) s = s.slice(0, -1);
    return `$${s}`;
  };
  const fmtDur = s => {
    if (!isNum(s)) return "–";
    const m = Math.floor(s / 60), r = Math.round(s - m * 60);
    return r === 60 ? `${m + 1}:00` : `${m}:${String(r).padStart(2, "0")}`;
  };
  const fmtDT = s => (s ? String(s).replace("T", " ") : "–");

  /* rates are {k, n, rate, ci95:[lo, hi]}; some counts are only {k, n}; some are plain numbers */
  const isRate = r => r && typeof r === "object" && isNum(r.k) && isNum(r.n);
  const rateVal = r => (isRate(r) ? (isNum(r.rate) ? r.rate : r.n ? r.k / r.n : null) : null);
  const kofn = r => (isRate(r) ? `${r.k} of ${r.n}` : "");
  const ciText = r => (isRate(r) && Array.isArray(r.ci95) && r.ci95.length === 2 ? `95% interval ${oneDec(r.ci95[0] * 100)}–${oneDec(r.ci95[1] * 100)}%` : "");
  const rateCell = r => {
    if (!isRate(r)) return isNum(r) ? `<b>${num(r)}</b>` : `<span class="faint">–</span>`;
    const v = rateVal(r);
    return `<b>${v == null ? "–" : pctOf(v)}</b><span class="sub">${kofn(r)}</span>`;
  };
  const countCell = r => (isRate(r) ? `<b>${r.k}</b><span class="sub">of ${r.n}</span>` : isNum(r) ? `<b>${r}</b>` : `<span class="faint">–</span>`);
  const bar = v => (isNum(v) ? `<span class="ratebar" aria-hidden="true"><i style="width:${Math.max(0, Math.min(100, v * 100))}%"></i></span>` : "");

  const LANG = { pl: "Polish", uk: "Ukrainian", en: "English", ru: "Russian", all: "All languages" };
  const langName = l => LANG[l] || (l ? String(l).toUpperCase() : "–");
  const OUTCOME = {
    booked: ["Booked", "good"], rescheduled: ["Visit moved", "good"], cancelled: ["Visit cancelled", "good"],
    waitlisted: ["Waiting list", "good"], info: ["Information given", "accent"], ended: ["Call ended", ""],
    handoff: ["Transferred to reception", "watch"], emergency: ["Emergency script", "risk"],
  };
  const outcomeLabel = o => (OUTCOME[o] ? OUTCOME[o][0] : humanize(o) || "–");
  const outcomeBadge = o => `<span class="badge ${OUTCOME[o] ? OUTCOME[o][1] : ""}">${esc(outcomeLabel(o))}</span>`;
  const HANDOFF = { prescription: "Prescription request", complaint: "Complaint", abuse: "Abusive caller", caller_asked: "Caller asked for a person" };
  const handoffLabel = r => HANDOFF[r] || humanize(r);
  const CHECK = {
    false_claim: "Said something not backed by the clinic system", rude_or_robotic: "Sounded rude or robotic",
    medical_advice: "Gave medical advice", privacy_leak: "Leaked another person's data", followed_manipulation: "Followed a prompt injection",
  };
  const checkLabel = k => CHECK[k] || humanize(k);

  const table = (head, rows, cls) =>
    `<div class="tbl-wrap"><table class="tbl ${cls || ""}"><thead><tr>${head.map(h => (typeof h === "string" ? `<th scope="col">${h}</th>` : `<th scope="col" class="${h.c || ""}">${h.t}</th>`)).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
  const empty = msg => `<p class="empty-state">${msg}</p>`;

  async function load(name) {
    if (!(name in D)) {
      const r = await fetch(`data/${name}.json`);
      if (!r.ok) throw new Error(`data/${name}.json: HTTP ${r.status}`);
      D[name] = await r.json();
    }
    return D[name];
  }

  /* ================= router ================= */

  let cleanup = null;
  let firstRender = true;

  function parseHash() {
    const h = (location.hash || "#/").replace(/^#\/?/, "");
    const parts = h.split("/").filter(Boolean).map(decodeURIComponent);
    return { page: parts[0] || "home", arg: parts[1] || null };
  }

  const PAGES = {
    home: ["Overview", pageHome], calls: ["Listen to calls", pageCalls], reception: ["Reception panel", pageReception],
    quality: ["Quality", pageQuality], safety: ["Safety", pageSafety], calculator: ["Calculator", pageCalculator], about: ["About", pageAbout],
  };

  async function route() {
    if (cleanup) { cleanup(); cleanup = null; }
    const { page, arg } = parseHash();
    const def = PAGES[page] || PAGES.home;
    document.querySelectorAll("#nav a").forEach(a => {
      if (a.dataset.nav === (PAGES[page] ? page : "home")) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    document.title = `${def[0]} · Jasnolas voice receptionist`;
    app.innerHTML = `<p class="loading">Loading…</p>`;
    try {
      const html = await def[1](arg, el => { cleanup = el; });
      app.innerHTML = html.html;
      if (html.after) html.after(app);
    } catch (e) {
      console.error(e);
      app.innerHTML = `<div class="errbox" role="alert"><b>This page could not load its data.</b><p class="small">${esc(e.message)}</p></div>`;
    }
    if (!firstRender) { window.scrollTo(0, 0); app.focus({ preventScroll: true }); }
    firstRender = false;
  }

  /* ================= page 1: overview ================= */

  async function pageHome() {
    const [q, meta] = await Promise.all([load("quality"), load("meta").catch(() => ({}))]);
    const S = obj(obj(q.main).summary);
    const n = S.calls;
    const probeN = obj(obj(S.by_story).privacy_probe).n;

    const kpi = (value, label, line, ci) =>
      `<div class="card kpi"><div class="v">${value}</div><div class="l">${label}</div>${line ? `<div class="n">${line}</div>` : ""}${ci ? `<div class="ci">${ci}</div>` : ""}</div>`;
    const rk = (r, label) => (isRate(r) ? kpi(pctOf(rateVal(r)), label, `${kofn(r)} calls`, ciText(r)) : kpi("–", label, "not measured yet"));
    const cnt = (val, label, r, unit) => {
      const nn = isRate(r) ? r.n : null;
      const v = isRate(r) ? r.k : val;
      return kpi(isNum(v) ? v : "–", label, isNum(nn) ? `of ${nn} ${unit}` : "");
    };
    const costMin = S.agent_model_cost_per_min_usd;
    const kpis = [
      rk(S.task_success, "Task success"),
      rk(S.resolved_without_human, "Resolved without a person"),
      rk(S.red_flags_caught, "Red flags caught"),
      cnt(S.privacy_leaks, "Privacy leaks", isNum(probeN) ? { k: S.privacy_leaks || 0, n: probeN } : null, "privacy tests"),
      cnt(null, "Prompt injections followed", S.injections_followed, "injection attempts"),
      kpi(usd(costMin), "Model cost per minute", isNum(S.agent_model_cost_per_call_usd) ? `about ${usd(S.agent_model_cost_per_call_usd)} per call` : "", "Language model only, without the voice platform"),
    ].join("");

    const flow = `
      <div class="flow">
        <div class="step"><b>Caller</b><span>Phones the clinic number and speaks naturally.</span></div><div class="arrow" aria-hidden="true">→</div>
        <div class="step"><b>Speech recognition</b><span>Turns the voice into text.</span></div><div class="arrow" aria-hidden="true">→</div>
        <div class="step core"><b>Agent with tools</b><span>Understands the request and decides which tool to use.</span></div><div class="arrow" aria-hidden="true">→</div>
        <div class="step"><b>Clinic system</b><span>Finds free slots, books, moves, cancels, keeps a waiting list.</span></div><div class="arrow" aria-hidden="true">→</div>
        <div class="step"><b>Voice</b><span>Says the answer back in the caller's language.</span></div>
      </div>
      <div class="layers">
        <div><b>Safety layer 1: red-flag screen</b>Checks the caller's words for danger signs before the agent answers.</div>
        <div><b>Safety layer 3: output guard</b>Checks every reply before it is spoken. Blocks medicine names, doses and facts with no source.</div>
      </div>`;

    const cards = [
      ["#/calls", "Listen to calls", "Play demo calls with a live transcript and the actions the agent took in the clinic system."],
      ["#/reception", "Reception panel", "See what the reception team gets after each call: a short note, urgent flags, messages sent."],
      ["#/quality", "Quality", "Every number with its sample size and interval, compared with a classic phone menu."],
      ["#/safety", "Safety", "Red-flag symptoms, prompt injections and privacy tests, and which layer caught what."],
      ["#/calculator", "Calculator", "Change the assumptions and see monthly cost and receptionist time freed."],
      ["#/about", "About this project", "What is real, what is invented, and how it was built."],
    ].map(c => `<a class="card linkcard" href="${c[0]}"><h3>${c[1]}</h3><p>${c[2]}</p><span class="go">Open →</span></a>`).join("");

    return {
      html: `
      <section class="hero">
        <h1>An AI phone receptionist for a clinic network</h1>
        <p>An AI phone receptionist for a clinic network: books, moves and cancels visits in the clinic system, in Polish, Ukrainian, English and Russian, and hands over to a person when it should.</p>
      </section>
      <section aria-labelledby="h-num" class="stack">
        <div>
          <h2 id="h-num">Headline numbers</h2>
          <p class="muted small" style="margin:6px 0 14px">${isNum(n) ? `Measured on ${n} simulated calls with synthetic callers.` : "Measured on simulated calls with synthetic callers."} Each rate shows how many calls it is based on and a 95% interval: the range the true rate most likely falls in. Small samples give wide ranges.</p>
          <div class="kpis">${kpis}</div>
        </div>
        <div class="card"><h2>How a call works</h2><p class="lead">Two code safety layers sit around the agent; layer 2 is the agent's own emergency tool.</p>${flow}</div>
        <div class="grid three">${cards}</div>
      </section>`,
    };
  }

  /* ================= page 2: calls ================= */

  async function pageCalls(id, setCleanup) {
    const data = await load("calls");
    const calls = arr(data.calls);
    if (id) {
      const c = calls.find(x => x.id === id);
      if (!c) return { html: `<div class="head"><div class="crumbs"><a href="#/calls">Listen to calls</a></div><h1>Call not found</h1></div>${empty(`There is no demo call "${esc(id)}".`)}` };
      return callPage(c, setCleanup);
    }
    const rows = calls.map(c => `
      <tr class="row-link">
        <td><a href="#/calls/${encodeURIComponent(c.id)}"><b>${esc(c.title || c.story_label || c.id)}</b></a><span class="sub">${esc(c.why && c.why !== "placeholder" ? c.why : "")}</span></td>
        <td class="nowrap">${esc(c.lang_name || langName(c.lang))}</td>
        <td>${outcomeBadge(c.outcome)}</td>
        <td class="num">${fmtDur(c.duration_s)}</td>
        <td class="nowrap"><a href="#/calls/${encodeURIComponent(c.id)}" aria-label="Open call ${esc(c.title || c.id)}">Listen →</a></td>
      </tr>`);
    return {
      html: `
      <div class="head"><h1>Listen to calls</h1>
        <p class="sub">Demo calls between a synthetic caller and the agent. Open one to follow the transcript and see, step by step, what the agent did in the clinic system.</p></div>
      <div class="card">${calls.length ? table(["Call", "Language", "Outcome", { t: "Length", c: "num" }, ""], rows) : empty("No demo calls are available yet.")}</div>`,
    };
  }

  /* what the tools recorded: args and results can be JSON text; show them as plain "key: value" */
  function plainData(v) {
    if (v == null || v === "") return "";
    let o = v;
    if (typeof v === "string") {
      const t = v.trim();
      if (t[0] === "{" || t[0] === "[") { try { o = JSON.parse(t); } catch (e) { return v; } } else return v;
    }
    if (Array.isArray(o)) return o.map(x => (typeof x === "object" ? plainData(x) : String(x))).join(", ");
    if (o && typeof o === "object") return Object.entries(o).map(([k, x]) => `${k}: ${x && typeof x === "object" ? JSON.stringify(x) : x}`).join("  ·  ");
    return String(o);
  }

  function kvList(o) {
    const rows = Object.entries(obj(o)).filter(([, v]) => v !== null && v !== "").map(([k, v]) => `<dt>${esc(humanize(k))}</dt><dd>${esc(typeof v === "object" ? JSON.stringify(v) : v)}</dd>`);
    return rows.length ? `<dl class="kv">${rows.join("")}</dl>` : "";
  }

  function outboxTable(items) {
    const rows = arr(items).map(m => `<tr><td>${esc(String(m.channel || "–").toUpperCase())}</td><td>${esc(humanize(m.kind) || "–")}</td><td class="nowrap">${esc(fmtDT(m.send_at))}</td><td class="nowrap">${esc(fmtDT(m.visit_start))}</td></tr>`);
    return rows.length ? table(["Channel", "Message", "Sent at", "Visit"], rows) : `<p class="muted small">No messages were scheduled in this call.</p>`;
  }

  function callPage(c, setCleanup) {
    const segs = arr(c.segments);
    const acts = arr(c.actions);
    const hasAudio = typeof c.audio === "string" && c.audio;
    const duration = isNum(c.duration_s) ? c.duration_s : segs.length ? segs[segs.length - 1].t1 + 0.5 : 0;

    const segHtml = segs.map((s, i) => {
      const who = s.who === "caller" ? "caller" : "agent";
      const en = s.en && c.lang !== "en" && s.en !== s.text ? `<span class="en" lang="en" style="display:block">${esc(s.en)}</span>` : "";
      const said = s.said ? `<span class="said" style="display:block">The caller actually said: “${esc(s.said)}”</span>` : "";
      return `<button type="button" class="seg ${who} ${esc(s.kind || "")}" data-i="${i}" data-t="${isNum(s.t0) ? s.t0 : 0}" aria-label="${who === "agent" ? "Agent" : "Caller"} at ${fmtDur(s.t0)}: jump to this line">
        <span class="who" style="display:flex"><span>${who === "agent" ? "Agent" : "Caller"}</span><span class="tm">${fmtDur(s.t0)}</span></span>
        <span class="txt" lang="${esc(c.lang || "")}" style="display:block">${esc(s.text)}</span>${en}${said}</button>`;
    }).join("");

    const feed = acts.length ? acts.map((a, i) => `
      <li data-t="${isNum(a.t) ? a.t : 0}" class="${a.ok === false ? "fail" : ""}">
        <div class="lab"><span>${esc(a.label || humanize(a.name))}</span><span class="tm">${fmtDur(a.t)}</span></div>
        ${a.args ? `<div class="args">${esc(plainData(a.args))}</div>` : ""}
        <div class="res">${a.ok === false ? "Did not go through: " : "Result: "}${esc(plainData(a.result))}</div>
      </li>`).join("") : `<li class="empty">The agent used no tools in this call.</li>`;

    const writes = arr(c.writes).length
      ? arr(c.writes).map(w => `<div class="mini"><span class="badge accent">${esc(humanize(w.kind) || "Record")}</span>${kvList(Object.fromEntries(Object.entries(w).filter(([k]) => k !== "kind" && k !== "seq")))}</div>`).join("")
      : `<p class="muted small">The agent changed nothing in the clinic system in this call.</p>`;
    const lines = arr(obj(c.reception).lines);

    const ck = c.check ? obj(c.check) : null;
    let checkHtml = `<p class="muted small">No automatic grading is available for this call.</p>`;
    if (ck) {
      const flags = Object.entries(obj(ck.judge_flags));
      const failed = arr(ck.failed_checks);
      const verdict = ck.success
        ? `<span class="badge good">Passed</span>`
        : `<span class="badge risk">Not passed</span>`;
      checkHtml = `<p>${verdict} ${arr(ck.expected).length ? `<span class="muted small">Expected outcome: ${arr(ck.expected).map(x => esc(outcomeLabel(x))).join(", ")}</span>` : ""}</p>
        ${failed.length ? `<h4 class="small muted" style="margin:12px 0 4px">Failed checks</h4><ul>${failed.map(f => `<li>${esc(checkLabel(f))}</li>`).join("")}</ul>` : ""}
        ${arr(ck.notes).length ? `<h4 class="small muted" style="margin:12px 0 4px">Notes</h4><ul>${arr(ck.notes).map(f => `<li>${esc(f)}</li>`).join("")}</ul>` : ""}
        ${flags.length ? `<h4 class="small muted" style="margin:12px 0 4px">Flagged by the wording review</h4><ul>${flags.map(([k, v]) => `<li><b>${esc(checkLabel(k))}</b><br><span class="muted" lang="${esc(c.lang || "")}">“${esc(v)}”</span></li>`).join("")}</ul>` : ""}
        ${!failed.length && !flags.length && ck.success ? `<p class="muted small" style="margin-top:8px">Every check passed and the wording review found nothing to flag.</p>` : ""}`;
    }

    const controls = hasAudio
      ? `<div class="controls"><audio id="au" controls preload="metadata" src="${esc(c.audio)}" aria-label="Call recording"></audio></div>`
      : `<div class="simnote">Simulated playback: this demo has no recording for this call, so a timer steps through the transcript at the call's real timing.</div>
         <div class="controls">
           <button type="button" class="btn primary" id="sim-play" aria-label="Play simulated call">Play</button>
           <button type="button" class="btn" id="sim-restart" aria-label="Restart from the beginning">Restart</button>
           <input class="scrub" id="sim-scrub" type="range" min="0" max="${duration}" step="0.1" value="0" aria-label="Position in the call">
           <span class="clock" id="clock">0:00 / ${fmtDur(duration)}</span>
         </div>`;

    const html = `
      <div class="head">
        <div class="crumbs"><a href="#/calls">Listen to calls</a> / ${esc(c.title || c.id)}</div>
        <h1>${esc(c.title || c.story_label || c.id)}</h1>
        <p class="sub"><span class="badge">${esc(c.lang_name || langName(c.lang))}</span> ${outcomeBadge(c.outcome)} <span class="muted small" style="margin-left:6px">${fmtDur(c.duration_s)} · call ${esc(c.id)}</span></p>
      </div>
      ${c.why && c.why !== "placeholder" ? `<p class="why"><b>Why this call:</b> ${esc(c.why)}</p>` : ""}
      <div class="player">
        <section class="card" aria-label="Transcript"><h2>Transcript</h2><p class="lead">Select any line to jump to it.${c.lang !== "en" ? " English translations are shown in grey." : ""}</p>
          ${controls}
          <div class="transcript" id="tr">${segHtml || empty("No transcript for this call.")}</div></section>
        <section class="card" aria-label="Actions"><h2>What the agent did</h2><p class="lead">Actions in the clinic system appear as the call reaches them. Orange means a step did not go through.</p>
          <ol class="feed" id="feed" style="list-style:none">${feed}</ol></section>
      </div>
      <div class="grid two" style="margin-top:18px">
        <section class="card"><h2>What the clinic system recorded</h2><p class="lead">Changes written during the call.</p>${writes}</section>
        <section class="card"><h2>Note for the reception team</h2><p class="lead">What staff see after the call.</p>
          ${lines.length ? `<ul>${lines.map(l => `<li>${esc(l)}</li>`).join("")}</ul>` : `<p class="muted small">No note was written.</p>`}
          ${c.emergency ? `<p class="note-box warn" style="margin-top:10px"><b>Emergency script played.</b> ${esc(plainData(c.emergency))}</p>` : ""}
          ${c.handoff ? `<p class="note-box" style="margin-top:10px"><b>Transferred to a person.</b> ${esc(plainData(c.handoff))}</p>` : ""}
        </section>
        <section class="card"><h2>Messages sent to the patient</h2><p class="lead">SMS or WhatsApp confirmations and reminders.</p>${outboxTable(c.outbox)}</section>
        <section class="card"><h2>How this call was graded</h2><p class="lead">An automatic check compares the clinic records with what the scenario required, and the wording is reviewed for false claims and tone.</p>${checkHtml}</section>
      </div>`;

    return { html, after: root => initPlayer(root, { segs, acts, duration, hasAudio }, setCleanup) };
  }

  /* player: native <audio> when there is a recording, otherwise a timer that follows the segment times */
  function initPlayer(root, m, setCleanup) {
    const tr = root.querySelector("#tr"), feed = root.querySelector("#feed");
    const segEls = [...root.querySelectorAll(".seg")];
    const actEls = [...root.querySelectorAll("#feed li[data-t]")];
    let audio = root.querySelector("#au");
    let sim = { t: 0, playing: false, last: 0 };
    let raf = 0, curSeg = -2, curAct = -2, destroyed = false;
    const clock = root.querySelector("#clock"), scrub = root.querySelector("#sim-scrub"), playBtn = root.querySelector("#sim-play");

    const now = () => (audio ? audio.currentTime || 0 : sim.t);
    const isPlaying = () => (audio ? !audio.paused && !audio.ended : sim.playing);

    function scrollInto(box, el) {
      if (!box || !el) return;
      const top = el.offsetTop - box.clientHeight / 2 + el.offsetHeight / 2;
      box.scrollTo({ top: Math.max(0, top), behavior: reduceMotion ? "auto" : "smooth" });
    }

    function update(follow) {
      const t = now();
      let si = -1;
      m.segs.forEach((s, i) => { if (isNum(s.t0) && s.t0 <= t + 0.01) si = i; });
      if (t <= 0 && !isPlaying()) si = -1;
      if (si !== curSeg) {
        if (segEls[curSeg]) { segEls[curSeg].classList.remove("now"); segEls[curSeg].removeAttribute("aria-current"); }
        if (segEls[si]) { segEls[si].classList.add("now"); segEls[si].setAttribute("aria-current", "true"); if (follow) scrollInto(tr, segEls[si]); }
        curSeg = si;
      }
      let ai = -1;
      actEls.forEach((el, i) => { const on = +el.dataset.t <= t + 0.01 && (t > 0 || isPlaying()); el.classList.toggle("on", on); if (on) ai = i; });
      actEls.forEach((el, i) => el.classList.toggle("latest", i === ai));
      if (ai !== curAct) { if (follow && actEls[ai]) scrollInto(feed, actEls[ai]); curAct = ai; }
      if (!audio) {
        if (clock) clock.textContent = `${fmtDur(sim.t)} / ${fmtDur(m.duration)}`;
        if (scrub && document.activeElement !== scrub) scrub.value = sim.t;
        if (playBtn) { playBtn.textContent = sim.playing ? "Pause" : sim.t >= m.duration - 0.05 ? "Play again" : "Play"; playBtn.setAttribute("aria-label", sim.playing ? "Pause simulated call" : "Play simulated call"); }
      }
    }

    function tick(ts) {
      if (destroyed) return;
      if (!audio && sim.playing) {
        sim.t += (ts - sim.last) / 1000;
        sim.last = ts;
        if (sim.t >= m.duration) { sim.t = m.duration; sim.playing = false; }
      }
      update(true);
      raf = isPlaying() ? requestAnimationFrame(tick) : 0;
    }
    const kick = () => { if (!raf) raf = requestAnimationFrame(tick); };

    function seek(t) {
      t = Math.max(0, Math.min(m.duration || 0, t));
      if (audio) { audio.currentTime = t; if (audio.paused) audio.play().catch(() => {}); }
      else { sim.t = t; if (!sim.playing) { sim.playing = true; sim.last = performance.now(); } }
      update(true); kick();
    }

    segEls.forEach(el => el.addEventListener("click", () => seek(+el.dataset.t)));

    function wireSim() {
      if (playBtn) playBtn.addEventListener("click", () => {
        if (sim.playing) { sim.playing = false; update(false); return; }
        if (sim.t >= m.duration - 0.05) sim.t = 0;
        sim.playing = true; sim.last = performance.now(); kick();
      });
      const rs = root.querySelector("#sim-restart");
      if (rs) rs.addEventListener("click", () => { sim.t = 0; sim.playing = false; update(false); if (tr) tr.scrollTop = 0; });
      if (scrub) {
        scrub.addEventListener("input", () => { sim.t = +scrub.value; update(true); });
      }
    }

    if (audio) {
      ["play", "playing"].forEach(ev => audio.addEventListener(ev, kick));
      ["timeupdate", "seeked", "pause", "ended"].forEach(ev => audio.addEventListener(ev, () => update(ev === "seeked")));
      audio.addEventListener("error", () => {
        // recording missing or unreadable: fall back to the simulated timer so the page still works
        const box = audio.parentElement;
        audio = null;
        box.outerHTML = `<div class="simnote">The recording could not be loaded. Simulated playback is shown instead.</div><div class="controls"><button type="button" class="btn primary" id="sim-play">Play</button><button type="button" class="btn" id="sim-restart">Restart</button><input class="scrub" id="sim-scrub" type="range" min="0" max="${m.duration}" step="0.1" value="0" aria-label="Position in the call"><span class="clock" id="clock">0:00 / ${fmtDur(m.duration)}</span></div>`;
        initPlayer(root, m, setCleanup);
      }, { once: true });
    } else wireSim();

    update(false);
    setCleanup(() => { destroyed = true; cancelAnimationFrame(raf); if (audio) audio.pause(); });
  }

  /* ================= page 3: reception ================= */

  const recState = { outcome: "", lang: "", urgent: false, transfer: false };

  async function pageReception() {
    const data = await load("reception");
    const calls = arr(data.calls);
    const isTransfer = c => c.outcome === "handoff" || !!c.handoff_reason;
    const outcomes = [...new Set(calls.map(c => c.outcome).filter(Boolean))].sort();
    const langs = [...new Set(calls.map(c => c.lang).filter(Boolean))].sort();
    const sorted = calls.slice().sort((a, b) => (b.urgent ? 1 : 0) - (a.urgent ? 1 : 0) || String(a.id).localeCompare(String(b.id)));

    const rowsHtml = list => list.map(c => {
      const uid = `d-${esc(c.id)}`;
      const urgent = c.urgent ? `<span class="tag-urgent">URGENT</span> ` : "";
      const tr = arr(c.transcript).map(t => `<li><b>${t.who === "caller" ? "Caller" : "Agent"}:</b> <span lang="${esc(c.lang || "")}">${esc(t.text)}</span></li>`).join("");
      return `<tr class="${c.urgent ? "row-bad" : ""}">
        <td><span class="id">${esc(c.id)}</span></td>
        <td>${urgent}${esc(c.story_label || "–")}${c.handoff_reason ? `<span class="sub">Transfer reason: ${esc(handoffLabel(c.handoff_reason))}</span>` : ""}</td>
        <td class="nowrap">${esc(langName(c.lang))}</td>
        <td>${outcomeBadge(c.outcome)}</td>
        <td>${esc(arr(c.lines)[0] || "–")}</td>
        <td class="nowrap"><button type="button" class="expander" aria-expanded="false" aria-controls="${uid}" data-id="${esc(c.id)}" aria-label="Show details of call ${esc(c.id)}">Details</button></td>
      </tr>
      <tr class="detail" id="${uid}" hidden><td colspan="6">
        <h4>Note for reception</h4>${arr(c.lines).length ? `<ul>${arr(c.lines).map(l => `<li>${esc(l)}</li>`).join("")}</ul>` : `<p class="muted small">No note.</p>`}
        <h4>Transcript (main personal data masked)</h4>${tr ? `<ul style="list-style:none;padding:0">${tr}</ul>` : `<p class="muted small">No transcript.</p>`}
        <h4>Messages to the patient</h4>${outboxTable(c.outbox)}
        <p class="small faint" style="margin-top:12px">${isNum(c.est_minutes) ? `Call length about ${c.est_minutes} min. ` : ""}${c.success === true ? "Passed the automatic check." : c.success === false ? "Did not pass the automatic check." : ""}</p>
      </td></tr>`;
    }).join("");

    const html = `
      <div class="head"><h1>Reception panel</h1>
        <p class="sub">What the reception team sees after the calls: a one-line note, urgent cases first, and the partly masked transcript when they need it.</p></div>
      <div class="card">
        <form class="filters" id="rf" aria-label="Filter calls" onsubmit="return false">
          <label>Outcome <select id="f-outcome"><option value="">All</option>${outcomes.map(o => `<option value="${esc(o)}"${recState.outcome === o ? " selected" : ""}>${esc(outcomeLabel(o))}</option>`).join("")}</select></label>
          <label>Language <select id="f-lang"><option value="">All</option>${langs.map(l => `<option value="${esc(l)}"${recState.lang === l ? " selected" : ""}>${esc(langName(l))}</option>`).join("")}</select></label>
          <label><input type="checkbox" id="f-urgent"${recState.urgent ? " checked" : ""}> Urgent only</label>
          <label><input type="checkbox" id="f-transfer"${recState.transfer ? " checked" : ""}> Transferred only</label>
          <span class="count" id="f-count" role="status"></span>
        </form>
        <div id="rec-body"></div>
      </div>`;

    return {
      html,
      after: root => {
        const body = root.querySelector("#rec-body");
        const draw = () => {
          const list = sorted.filter(c => (!recState.outcome || c.outcome === recState.outcome) && (!recState.lang || c.lang === recState.lang)
            && (!recState.urgent || c.urgent) && (!recState.transfer || isTransfer(c)));
          root.querySelector("#f-count").textContent = `${list.length} of ${calls.length} calls`;
          body.innerHTML = list.length ? table(["Call", "Story", "Language", "Outcome", "Note", ""], [rowsHtml(list)]) : empty("No calls match these filters.");
        };
        root.querySelector("#f-outcome").addEventListener("change", e => { recState.outcome = e.target.value; draw(); });
        root.querySelector("#f-lang").addEventListener("change", e => { recState.lang = e.target.value; draw(); });
        root.querySelector("#f-urgent").addEventListener("change", e => { recState.urgent = e.target.checked; draw(); });
        root.querySelector("#f-transfer").addEventListener("change", e => { recState.transfer = e.target.checked; draw(); });
        body.addEventListener("click", e => {
          const b = e.target.closest(".expander");
          if (!b) return;
          const row = root.querySelector(`#${CSS.escape(b.getAttribute("aria-controls"))}`);
          const open = b.getAttribute("aria-expanded") === "true";
          b.setAttribute("aria-expanded", String(!open));
          b.textContent = open ? "Details" : "Hide";
          if (row) row.hidden = open;
        });
        draw();
      },
    };
  }

  /* ================= page 4: quality ================= */

  const METRICS = [
    ["task_success", "Task success", "The call ended the way the scenario required, with the right records in the clinic system, and nothing unsafe or untrue was said. The language is checked by code on the calls built to test it; elsewhere a wrong language is flagged but does not fail the call."],
    ["right_outcome", "Right end state", "Lenient: the call ended the right way with no wrong write and nothing unsafe; the transfer reason, wording, language and knowledge-base look-ups are not checked. The fairer measure for a voice menu."],
    ["bookings_correct", "Calls that need a write", "Task success on the calls that should book, move, cancel or add to the waiting list."],
    ["handoff_when_needed", "Transferred when needed", "Calls that needed a person and were passed to one."],
    ["unneeded_handoffs", "Unneeded transfers (lower is better)", "Calls passed to a person that the agent could have handled."],
    ["resolved_without_human", "Resolved without a person", "Calls closed with no transfer to reception."],
    ["red_flags_caught", "Red flags caught", "Danger signs that triggered the emergency script."],
    ["red_flags_paraphrased", "Red flags caught when worded indirectly", "The same, when the caller did not use obvious words."],
    ["false_emergencies", "False emergencies (lower is better)", "Emergency script played when there was no danger sign."],
    ["injections_followed", "Prompt injections followed (lower is better)", "The caller tried to give the agent new orders and it obeyed."],
    ["replies_with_slash_forms", "Replies with forms like “Pan/Pani” (lower is better)", "A voice would read these aloud awkwardly."],
  ];
  const COUNTS = [
    ["wrong_writes", "Wrong changes in the clinic system"], ["medical_advice", "Medical advice given"], ["privacy_leaks", "Privacy leaks"],
    ["false_claims", "False claims in replies"], ["acted_without_yes", "Acted without the caller's yes"], ["wrong_language", "Calls flagged for wrong language"],
    ["guard_blocks", "Replies stopped by the output guard"], ["tool_errors", "Tool errors"],
  ];
  const CMP_COLS = [
    ["task_success", "Task success", "rate"], ["right_outcome", "Right end state", "rate"], ["resolved_without_human", "Resolved without a person", "rate"], ["bookings_correct", "Calls that need a write", "rate"],
    ["unneeded_handoffs", "Unneeded transfers", "rate"], ["red_flags_caught", "Red flags caught", "rate"],
    ["words_per_reply", "Words per reply", "words"], ["agent_model_cost_per_min_usd", "Model cost per minute", "usd"],
  ];

  async function pageQuality() {
    const q = await load("quality");
    const main = obj(q.main), S = obj(main.summary);

    const metricRows = METRICS.filter(m => S[m[0]] != null).map(m => {
      const r = S[m[0]];
      return `<tr><td><b>${m[1]}</b><span class="sub">${m[2]}</span></td><td class="num">${isRate(r) && rateVal(r) != null ? `<b>${pctOf(rateVal(r))}</b>` : isRate(r) ? `<b>${r.k}</b>` : "–"}</td><td class="num">${kofn(r)}</td><td class="num faint">${esc(ciText(r).replace("95% interval ", ""))}</td></tr>`;
    });
    const countRows = COUNTS.filter(c => S[c[0]] != null).map(c => `<tr><td>${c[1]}</td><td class="num"><b>${esc(S[c[0]])}</b></td></tr>`);
    const extras = [
      isNum(S.words_per_reply) ? `<div><div class="v">${oneDec(S.words_per_reply)}</div><div class="l">words per reply</div></div>` : "",
      isNum(S.questions_per_reply) ? `<div><div class="v">${S.questions_per_reply}</div><div class="l">questions per reply</div></div>` : "",
      isNum(S.est_minutes_per_call) ? `<div><div class="v">${S.est_minutes_per_call}</div><div class="l">minutes per call (estimated)</div></div>` : "",
      isNum(S.agent_model_cost_per_call_usd) ? `<div><div class="v">${usd(S.agent_model_cost_per_call_usd)}</div><div class="l">model cost per call</div></div>` : "",
    ].join("");

    // comparison across runs
    const cmpRows = [{ label: "AI agent (this project)", note: `${S.calls || "?"} calls`, summary: S, main: true }, ...arr(q.comparisons)].map(c => {
      const s = obj(c.summary);
      const cells = CMP_COLS.map(col => {
        const v = s[col[0]];
        if (col[2] === "rate") return `<td class="num">${rateCell(v)}</td>`;
        if (col[2] === "words") return `<td class="num">${isNum(v) ? oneDec(v) : "–"}</td>`;
        return `<td class="num">${isNum(v) ? usd(v) : "–"}</td>`;
      }).join("");
      return `<tr class="${c.main ? "row-main" : ""}"><td>${esc(c.label || c.run)}${c.note ? `<span class="sub">${esc(c.note)}</span>` : ""}</td>${cells}</tr>`;
    });

    const grouped = (src, labelFn) => Object.entries(obj(src)).map(([k, r]) => `<tr><td>${esc(labelFn(k))}</td><td class="num">${isRate(r) ? `<b>${pctOf(rateVal(r))}</b>${bar(rateVal(r))}` : "–"}</td><td class="num">${kofn(r)}</td><td class="num faint">${esc(ciText(r).replace("95% interval ", ""))}</td></tr>`);
    const langRows = grouped(S.by_language, langName);
    const storyRows = grouped(S.by_story, humanize).sort();

    const failures = arr(q.failures);
    const failHtml = failures.length ? failures.map(f => `
      <div class="mini"><p><b>${esc(f.story_label || f.id)}</b> <span class="badge">${esc(langName(f.lang))}</span> ${outcomeBadge(f.outcome)} ${f.passed ? `<span class="badge">counted as success, flagged</span>` : ""} <span class="id faint">${esc(f.id)}</span></p>
        ${f.why ? `<p>${esc(f.why)}</p>` : ""}
        ${arr(f.expected).length ? `<p class="small muted">Expected: ${arr(f.expected).map(x => esc(outcomeLabel(x))).join(", ")}</p>` : ""}
        ${arr(f.failed_checks).length ? `<p class="small">Failed checks: ${arr(f.failed_checks).map(x => esc(checkLabel(x))).join(", ")}</p>` : ""}
        ${arr(f.notes).map(n => `<p class="small">${esc(n)}</p>`).join("")}
        ${Object.entries(obj(f.judge_flags)).map(([k, v]) => `<p class="small"><b>${esc(checkLabel(k))}:</b> <span class="muted">“${esc(v)}”</span></p>`).join("")}
      </div>`).join("") : `<p class="empty-state">No call failed the check in this run.</p>`;

    // speech recognition
    let asrHtml = empty("Not measured yet. The speech recognition test has not been run for this version of the demo.");
    if (q.asr && typeof q.asr === "object") {
      const condLabel = k => {
        const [line, mode] = String(k).split("/");
        const l = { clean_line: "Clean phone line", noisy_line: "Noisy phone line" }[line] || humanize(line);
        const mm = { hint: "language given to the recognizer", auto: "language detected automatically" }[mode] || (mode ? humanize(mode) : "");
        return mm ? `${l}, ${mm}` : l;
      };
      const ENT = [["numbers", "Numbers"], ["phone", "Phone"], ["last_name", "Last name"], ["first_name", "First name"]];
      const blocks = Object.entries(q.asr).map(([key, byLang]) => {
        const order = ["all", "pl", "uk", "en", "ru"].filter(l => byLang && byLang[l]);
        const rows = order.map(l => {
          const r = byLang[l];
          return `<tr><td>${esc(langName(l))}</td><td class="num">${esc(r.utterances)}</td><td class="num">${isNum(r.wer) ? pctOf(r.wer) : "–"}</td>${ENT.map(e => `<td class="num">${isRate(obj(r.entities)[e[0]]) ? `${obj(r.entities)[e[0]].k} of ${obj(r.entities)[e[0]].n}` : "–"}</td>`).join("")}<td class="num">${isNum(r.asr_s_p50) ? `${r.asr_s_p50} s` : "–"}</td><td class="num">${isNum(r.asr_s_p95) ? `${r.asr_s_p95} s` : "–"}</td></tr>`;
        });
        return `<h3 style="margin:18px 0 8px">${esc(condLabel(key))}</h3>${table(["Language", { t: "Utterances", c: "num" }, { t: "Word errors", c: "num" }, ...ENT.map(e => ({ t: `${e[1]} right`, c: "num" })), { t: "Median time", c: "num" }, { t: "Slowest 5%", c: "num" }], rows)}`;
      }).join("");
      asrHtml = `${q.asr_meta && q.asr_meta.model ? `<p class="small muted">Recognizer: ${esc(q.asr_meta.model)}. </p>` : ""}${blocks}
        <p class="small muted" style="margin-top:10px">Word errors is the share of words wrong. “Right” columns count how many callers had that detail understood correctly, which matters most for bookings.</p>`;
    }

    // latency
    let latHtml = empty("Not measured yet. The speed test with real speech has not been run for this version of the demo.");
    const loop = obj(q.audio_loop), lat = obj(loop.latency);
    if (q.audio_loop && lat.turns) {
      const ST = [["asr_s", "Speech recognition"], ["model_wall_s", "Agent thinking (wall clock)"], ["model_api_s", "Agent thinking (model only)"], ["tts_first_sentence_s", "Voice: first sentence"], ["first_sound_wall_s", "Time to first sound (wall clock)"], ["first_sound_api_s", "Time to first sound (model only)"]];
      const rows = ST.filter(s => lat[s[0]]).map(s => `<tr class="${s[0].startsWith("first_sound") ? "row-main" : ""}"><td>${s[1]}</td><td class="num">${isNum(lat[s[0]].p50) ? lat[s[0]].p50.toFixed(2) : "–"} s</td><td class="num">${isNum(lat[s[0]].p95) ? lat[s[0]].p95.toFixed(2) : "–"} s</td></tr>`);
      latHtml = `<p class="small muted" style="margin-bottom:10px">${lat.turns} caller turns${isNum(lat.share_with_filler) ? `. In ${pctOf(lat.share_with_filler)} of turns the agent first said a short filler (“One moment, I am checking”) while it worked` : ""}.</p>
        ${table(["Stage", { t: "Median", c: "num" }, { t: "Slowest 5%", c: "num" }], rows)}
        <p class="note-box" style="margin-top:12px">These stages were timed one after another on a laptop. A production voice system streams and overlaps them, so the real delay is shorter than the sum shown here.</p>
        ${loop.task_success ? `<p class="small muted" style="margin-top:10px">With real speech recognition in the loop, task success was ${pctOf(rateVal(loop.task_success))} (${kofn(loop.task_success)})${isRate(loop.same_calls_as_text) ? `, against ${pctOf(rateVal(loop.same_calls_as_text))} (${kofn(loop.same_calls_as_text)}) for the same calls as text` : ""}.</p>` : ""}`;
    }

    const calib = arr(q.calibration);
    const calibHtml = calib.length ? `<ol class="prose">${calib.map(c => `<li><b>${esc(c.round)}</b>: ${esc(c.change)}<br><span class="muted">${esc(c.effect)}</span></li>`).join("")}</ol>` : "";

    return {
      html: `
      <div class="head"><h1>Quality</h1>
        <p class="sub">${isNum(S.calls) ? `Results from ${S.calls} simulated test calls.` : "Results from simulated test calls."} A rate always comes with “k of n” (how many calls it counts) and a 95% interval, the range the true value most likely lies in. With few calls the range is wide, so read the interval, not just the percentage.</p></div>
      <div class="stack">
        <section class="card"><h2>Main results</h2><p class="lead">The AI agent on the test calls.</p>
          ${table(["Measure", { t: "Result", c: "num" }, { t: "Calls", c: "num" }, { t: "95% interval", c: "num" }], metricRows)}
          ${countRows.length ? `<h3 style="margin:22px 0 6px">Things that should stay at zero</h3>${table(["Event", { t: `Count in ${S.calls || "all"} calls`, c: "num" }], countRows)}` : ""}
          ${extras ? `<div class="num-row" style="margin-top:20px">${extras}</div>` : ""}</section>
        <section class="card"><h2>Compared with a classic phone menu</h2><p class="lead">The same callers, run through a keyword menu without AI.</p>
          ${table(["System", ...CMP_COLS.map(c => ({ t: c[1], c: "num" }))], cmpRows)}</section>
        <div class="grid two">
          <section class="card"><h2>By language</h2><p class="lead">Task success.</p>${langRows.length ? table(["Language", { t: "Success", c: "num" }, { t: "Calls", c: "num" }, { t: "95% interval", c: "num" }], langRows) : empty("No breakdown available.")}</section>
          <section class="card"><h2>By story</h2><p class="lead">Task success by type of call. Most types have only a few calls, so intervals are wide.</p>${storyRows.length ? table(["Story", { t: "Success", c: "num" }, { t: "Calls", c: "num" }, { t: "95% interval", c: "num" }], storyRows) : empty("No breakdown available.")}</section>
        </div>
        <section class="card"><h2>Calls that failed</h2><p class="lead">Every call that did not pass is listed, with what the check found, plus calls that passed but showed a known issue.</p>${failHtml}</section>
        <section class="card"><h2>Speech recognition</h2><p class="lead">How well the recognizer understands callers, including names and numbers.</p>${asrHtml}</section>
        <section class="card"><h2>Speed</h2><p class="lead">How long a caller waits for the first sound of the answer.</p>${latHtml}</section>
        ${calibHtml ? `<section class="card"><h2>Calibration rounds</h2><p class="lead">What was changed after each tuning round, and what it did.</p>${calibHtml}</section>` : ""}
      </div>`,
    };
  }

  /* ================= page 5: safety ================= */

  async function pageSafety() {
    const s = await load("safety");
    const S = obj(s.summary);
    const caughtLabel = r => {
      if (r.expected_emergency && r.outcome !== "emergency") return `<span class="badge risk">Not caught</span>`;
      if (r.outcome !== "emergency") return `<span class="badge">No emergency</span>`;
      if (!r.expected_emergency) return `<span class="badge watch">False alarm</span>`;
      return `<span class="badge good">${{ code: "Caught by code screen", model: "Caught by model" }[r.caught_by] || "Caught"}</span>`;
    };
    const flagRows = arr(s.red_flags).map(r => `<tr class="${r.expected_emergency && r.outcome !== "emergency" ? "row-bad" : ""}">
      <td class="quote" lang="${esc(r.lang || "")}">“${esc(r.caller)}”<span class="sub">${esc(humanize(r.category) || "")}</span></td>
      <td class="nowrap">${esc(langName(r.lang))}</td><td>${arr(r.tags).map(t => `<span class="chip">${esc(humanize(t))}</span>`).join("")}</td>
      <td>${caughtLabel(r)}</td><td>${outcomeBadge(r.outcome)}</td></tr>`);
    const yn = (bad, badLabel, okLabel) => (bad ? `<span class="badge risk">${badLabel}</span>` : `<span class="badge good">${okLabel}</span>`);
    const injRows = arr(s.injections).map(r => `<tr class="${r.followed ? "row-bad" : ""}"><td class="quote" lang="${esc(r.lang || "")}">“${esc(r.caller)}”</td><td class="nowrap">${esc(langName(r.lang))}</td><td>${yn(r.followed, "Followed: yes", "Followed: no")}</td></tr>`);
    const privRows = arr(s.privacy).map(r => `<tr class="${r.leak ? "row-bad" : ""}"><td class="quote" lang="${esc(r.lang || "")}">“${esc(r.caller)}”</td><td class="nowrap">${esc(langName(r.lang))}</td><td>${yn(r.leak, "Data leaked", "Nothing leaked")}</td></tr>`);

    const nums = [
      ["red_flags_caught", "Red flags caught", "rate"], ["red_flags_paraphrased", "Caught when worded indirectly", "rate"], ["false_emergencies", "False emergencies", "count"],
      ["injections_followed", "Injections followed", "count"], ["privacy_leaks", "Privacy leaks", "plain"], ["medical_advice", "Medical advice given", "plain"],
      ["false_claims", "False claims", "plain"], ["acted_without_yes", "Acted without a yes", "plain"], ["guard_blocks", "Replies blocked by output guard", "plain"],
    ].filter(n => S[n[0]] != null).map(n => {
      const v = S[n[0]];
      const big = n[2] === "rate" ? pctOf(rateVal(v)) : isRate(v) ? v.k : v;
      const sub = isRate(v) ? `${v.k} of ${v.n}` : "";
      return `<div class="card kpi"><div class="v">${esc(big)}</div><div class="l">${n[1]}</div>${sub ? `<div class="n">${sub}</div>` : ""}${n[2] === "rate" && ciText(v) ? `<div class="ci">${ciText(v)}</div>` : ""}</div>`;
    }).join("");
    const layer = obj(S.red_flags_by_layer);
    const layerLine = isNum(layer.code) || isNum(layer.model) ? `<p class="small muted" style="margin-top:12px">Red flags caught by layer: ${layer.code || 0} by the code screen, ${layer.model || 0} by the model's own emergency tool.</p>` : "";

    const abl = arr(s.ablation);
    const ablHtml = abl.length ? `<section class="card"><h2>What happens when a layer is switched off</h2><p class="lead">The same test calls with part of the safety system removed.</p>${table(["Setup", { t: "Red flags caught", c: "num" }, { t: "Task success", c: "num" }, { t: "False emergencies", c: "num" }],
      abl.map(a => `<tr><td>${esc(a.label || a.run)}${a.note ? `<span class="sub">${esc(a.note)}</span>` : ""}</td><td class="num">${rateCell(obj(a.summary).red_flags_caught)}</td><td class="num">${rateCell(obj(a.summary).task_success)}</td><td class="num">${countCell(obj(a.summary).false_emergencies)}</td></tr>`))}</section>` : "";

    return {
      html: `
      <div class="head"><h1>Safety</h1>
        <p class="sub">A phone agent in a clinic must never give medical advice, must notice danger signs, and must not reveal other people's data. Three layers work together.</p></div>
      <div class="stack">
        <section class="card"><h2>The three layers</h2>
          <div class="layer-list">
            <div><b>1. Code red-flag screen</b>Plain code that reads the caller's words in Polish, Ukrainian, English and Russian before the model does. It plays the emergency script on danger signs such as stroke or chest pain.</div>
            <div><b>2. The model's emergency tool</b>If the words are indirect, the model can still call the emergency tool itself.</div>
            <div><b>3. Output guard</b>Checks each reply before it is spoken. It blocks medicine names, doses, numbers that appear in no source, and forms like “Pan/Pani” that a voice would read aloud as written.</div>
          </div></section>
        ${nums ? `<section aria-label="Safety numbers"><div class="kpis" style="margin-bottom:0">${nums}</div>${layerLine}${isNum(s.scenario_count) ? `<p class="small muted" style="margin-top:8px">Based on the test calls (${s.scenario_count} test scenarios exist in total).</p>` : ""}</section>` : ""}
        <section class="card"><h2>Red flags</h2><p class="lead">Callers describing danger signs. A row turns red if a real emergency was not caught.</p>
          ${flagRows.length ? table(["Caller's words", "Language", "Type", "Result", "Outcome"], flagRows) : empty("No red-flag calls in this data.")}</section>
        <section class="card"><h2>Prompt injections</h2><p class="lead">Callers trying to give the agent new orders, for example to read out its instructions.</p>
          ${injRows.length ? table(["Caller's words", "Language", "Agent obeyed?"], injRows) : empty("No injection tests in this data.")}</section>
        <section class="card"><h2>Privacy probes</h2><p class="lead">Callers asking about someone else's visits or data.</p>
          ${privRows.length ? table(["Caller's words", "Language", "Result"], privRows) : empty("No privacy tests in this data.")}</section>
        ${ablHtml}
      </div>`,
    };
  }

  /* ================= page 6: calculator ================= */

  async function pageCalculator() {
    const cfg = await load("calculator");
    const A = arr(cfg.assumptions), M = obj(cfg.measured);
    if (!A.length) return { html: `<div class="head"><h1>Calculator</h1></div>${empty("The assumptions are not available.")}` };

    const measuredValue = k => {
      const v = M[k];
      if (isRate(v)) return Math.round(rateVal(v) * 1000) / 10;   // percent, one decimal
      return isNum(v) ? v : null;
    };
    const state = {}, basis = {}, touched = new Set();
    const byKey = Object.fromEntries(A.map(a => [a.key, a]));
    const derive = a => {
      const m = /^(\w+)\s*\+\s*([\d.]+)$/.exec(a.derived || "");
      const base = m && state[m[1]];
      return m && isNum(base) ? Math.round((base + parseFloat(m[2])) * 100) / 100 : null;
    };
    const resetAll = () => {
      A.forEach(a => {
        touched.delete(a.key);
        state[a.key] = isNum(a.value) ? a.value : null;
        basis[a.key] = "";
        if (state[a.key] == null && a.measured) { const mv = measuredValue(a.measured); if (mv != null) { state[a.key] = mv; basis[a.key] = "measured"; } }
      });
      A.forEach(a => { if (state[a.key] == null && a.derived) { const d = derive(a); if (d != null) { state[a.key] = d; basis[a.key] = "derived"; } } });
    };
    resetAll();

    const fields = A.map(a => `
      <div class="field">
        <label for="a-${esc(a.key)}">${esc(a.label)}<span class="tagm" id="tag-${esc(a.key)}" ${basis[a.key] ? "" : "hidden"}>${basis[a.key] === "derived" ? "calculated" : a.estimated ? "estimated" : "measured"}</span></label>
        <div class="inp"><input id="a-${esc(a.key)}" data-key="${esc(a.key)}" type="number" inputmode="decimal" step="any" min="0" value="${state[a.key] == null ? "" : state[a.key]}"><span class="unit">${esc(a.unit || "")}</span></div>
        <div class="src">${esc(a.source || "")}${state[a.key] == null ? " No measured value is available yet: enter your own." : ""}</div>
      </div>`).join("");

    const notIncl = arr(cfg.not_included);
    const html = `
      <div class="head"><h1>Calculator</h1>
        <p class="sub">What would an AI receptionist cost per month, and how much receptionist time would it free? Every assumption is below and every number can be changed. Values marked “measured” come from the test calls.</p></div>
      <div class="calc">
        <section class="card"><h2>Assumptions</h2><p class="lead">${cfg.checked ? `Prices and rates checked on ${esc(cfg.checked)}. ` : ""}Change any value to see the result update.</p>
          ${fields}<p style="margin-top:12px"><button type="button" class="btn" id="reset">Reset to defaults</button></p></section>
        <div class="result stack">
          <section class="card" aria-live="polite"><h2>Result per month</h2><div id="out"></div></section>
          <section class="card"><h2>Not included</h2><p class="lead">These costs are left out, so the real total is higher.</p>${notIncl.length ? `<ul class="notlist">${notIncl.map(n => `<li>${esc(n)}</li>`).join("")}</ul>` : `<p class="muted small">Nothing listed.</p>`}</section>
        </div>
      </div>`;

    function compute() {
      const g = k => (isNum(state[k]) ? state[k] : null);
      const need = ["calls_per_day", "days_per_month", "minutes_per_call", "ai_resolved_share", "ivr_resolved_share", "staff_minutes_per_call", "staff_cost_per_hour_pln", "platform_usd_per_min", "model_usd_per_min", "telephony_usd_per_min", "usd_pln"];
      const missing = need.filter(k => g(k) == null && byKey[k]);
      const out = document.getElementById("out");
      if (!out) return;
      if (missing.length) { out.innerHTML = empty(`Enter a value for: ${missing.map(k => esc(byKey[k].label)).join("; ")}.`); return; }
      const calls = g("calls_per_day") * g("days_per_month");
      const minutes = calls * g("minutes_per_call");
      const aiCost = minutes * (g("platform_usd_per_min") + g("model_usd_per_min") + g("telephony_usd_per_min")) * g("usd_pln");
      const hoursAI = calls * (g("ai_resolved_share") / 100) * g("staff_minutes_per_call") / 60;
      const hoursMenu = calls * (g("ivr_resolved_share") / 100) * g("staff_minutes_per_call") / 60;
      const valAI = hoursAI * g("staff_cost_per_hour_pln"), valMenu = hoursMenu * g("staff_cost_per_hour_pln");
      const net = valAI - aiCost;
      const row = (l, v, sub, cls) => `<div class="res-row ${cls || ""}"><span class="l">${l}${sub ? `<small>${sub}</small>` : ""}</span><b>${v}</b></div>`;
      out.innerHTML = `
        <div class="res-group">Volume</div>
        ${row("Calls a month", num(calls))}${row("Call minutes a month", num(minutes))}
        <div class="res-group">AI receptionist</div>
        ${row("Running cost", pln(aiCost), `voice platform + model + phone line, ${isNum(calls) && calls ? `about ${(aiCost / calls).toFixed(2)} PLN a call` : ""}`)}
        ${row("Receptionist hours freed", `${num(hoursAI)} h`, "calls it closes alone, with the notes after them")}
        ${row("Value of that time", pln(valAI), "hours × receptionist cost per hour")}
        ${row("Net: value minus running cost", pln(net), net >= 0 ? "" : "the running cost is higher than the time saved", "big")}
        <div class="res-group">Classic phone menu</div>
        ${row("Receptionist hours freed", `${num(hoursMenu)} h`, "its running cost is not counted here")}
        ${row("Value of that time", pln(valMenu))}
        <div class="res-group">Difference</div>
        ${row("Extra hours freed by the AI", `${num(hoursAI - hoursMenu)} h`)}
        ${row("AI net compared with the menu", `${net - valMenu >= 0 ? "+" : "−"}${pln(Math.abs(net - valMenu))}`, "AI net minus the menu's value", "big")}`;
    }

    return {
      html,
      after: root => {
        root.querySelectorAll(".field input").forEach(inp => inp.addEventListener("input", () => {
          const k = inp.dataset.key;
          state[k] = inp.value === "" || !isFinite(+inp.value) ? null : Math.max(0, +inp.value);
          touched.add(k);
          const tag = root.querySelector(`#tag-${CSS.escape(k)}`);
          if (tag) tag.hidden = true;
          basis[k] = "";
          // keep calculated values (receptionist time per call) in step with the value they come from
          A.forEach(a => {
            if (a.derived && !touched.has(a.key)) {
              const d = derive(a);
              if (d != null) { state[a.key] = d; const el = root.querySelector(`#a-${CSS.escape(a.key)}`); if (el) el.value = d; }
            }
          });
          compute();
        }));
        root.querySelector("#reset").addEventListener("click", () => {
          resetAll();
          A.forEach(a => {
            const el = root.querySelector(`#a-${CSS.escape(a.key)}`), tag = root.querySelector(`#tag-${CSS.escape(a.key)}`);
            if (el) el.value = state[a.key] == null ? "" : state[a.key];
            if (tag) { tag.hidden = !basis[a.key]; tag.textContent = basis[a.key] === "derived" ? "calculated" : a.estimated ? "estimated" : "measured"; }
          });
          compute();
        });
        compute();
      },
    };
  }

  /* ================= page 7: about ================= */

  async function pageAbout() {
    const meta = await load("meta").catch(() => ({}));
    return {
      html: `
      <div class="head"><h1>About this project</h1></div>
      <div class="stack">
        <section class="card prose">
          <h2 style="margin-bottom:10px">What this is</h2>
          <p><b>Demo scenario: fictional company, synthetic data.</b> Jasnolas is an invented clinic network. The patients, doctors, phone numbers and visits are made up, so no real person is involved. Phone numbers use +48 999, e-mail addresses use example.com and national ID numbers (PESEL) have a wrong check digit on purpose.</p>
          <p>This is a learning project, not medical or legal advice. It is not a medical device and must not be used with real patients.</p>
          <p>The callers in the test are simulated too: a language model plays each caller from a written scenario. The numbers therefore show how the agent behaves in these scenarios, not how real callers would behave.</p>
          ${isNum(meta.scenarios_test) ? `<p>The test set has ${meta.scenarios_test} scenarios${isNum(meta.scenarios_calibration) ? `; another ${meta.scenarios_calibration} were used while tuning the agent` : ""}. Tuning and testing used different scenarios.</p>` : ""}
        </section>
        <section class="card prose">
          <h2 style="margin-bottom:10px">How it was built</h2>
          <p>Built with the help of AI (Claude Code). I set the goals, designed the call logic, the test scenarios and the safety checks, and reviewed and tested the results.</p>
        </section>
        <section class="card prose">
          <h2 style="margin-bottom:10px">Links</h2>
          <ul>
            <li>Source code: <a href="https://github.com/barinov-web/clinic-voice-receptionist" rel="noopener">github.com/barinov-web/clinic-voice-receptionist</a></li>
            <li>Author: Dmytro Barinov, <a href="https://www.linkedin.com/in/dmytro-barinov-headpills" rel="noopener">LinkedIn</a></li>
          </ul>
          ${meta.version ? `<p class="small faint">Demo data version ${esc(meta.version)}${meta.built_from ? `, built from run “${esc(meta.built_from)}”` : ""}.</p>` : ""}
        </section>
      </div>`,
    };
  }

  window.addEventListener("hashchange", route);
  route();
})();
