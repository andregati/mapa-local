"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const KIND_TINT = {container: "accent", systemd: "pro", processo: "orange", cadastro: "warning"};

let snap = null, err = "", selId = null, timer = null, busy = false;

/* ---------- preferências e token ---------- */
const store = {
  get(k, d) { try { return localStorage.getItem("mapa." + k) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem("mapa." + k, v); } catch { /* sem storage: ignora */ } }
};
const qs = new URLSearchParams(location.search);
if (qs.get("token")) { try { sessionStorage.setItem("mapa-token", qs.get("token")); } catch { /* ignora */ } }
const token = (() => { try { return sessionStorage.getItem("mapa-token") || ""; } catch { return ""; } })();

/* ---------- utilidades ---------- */
const ago = sec => {
  const m = Math.max(1, Math.round(sec / 60));
  if (m < 60) return m + " min";
  const h = Math.round(m / 60);
  return h < 48 ? h + " h" : Math.round(h / 24) + " d";
};
const plabel = p => p.host && p.container ? `${p.host}→${p.container}` : p.host ? `${p.host}` : p.container ? `${p.container}` : "—";
const memTxt = mb => mb >= 1000 ? (mb / 1000).toFixed(1) + " GB" : Math.round(mb) + " MB";
const byId = () => Object.fromEntries(snap.services.map(s => [s.id, s]));
const since = s => s.events[0] ? ago(snap.generated_at - s.events[0].ts) : "—";

function tintOf(s, g, mode) {
  if (mode === "status") return s.kind === "cadastro" ? "warning" : s.online ? "success" : "neutral";
  if (mode === "tipo") return KIND_TINT[s.kind] || "neutral";
  if (mode === "rede") return g.tint;
  if (!s.online) return "neutral";
  return s.cpu < 20 ? "success" : s.cpu < 60 ? "warning" : "danger";
}
function legendFor(mode) {
  const L = {
    status: [["success", "online"], ["neutral", "parado"], ["warning", "só no cadastro"]],
    tipo: [["accent", "container"], ["pro", "systemd"], ["orange", "processo"], ["warning", "cadastro"]],
    cpu: [["success", "CPU abaixo de 20%"], ["warning", "20 a 60%"], ["danger", "acima de 60%"], ["neutral", "parado"]]
  };
  if (mode === "rede") return snap.groups.map(g => [g.tint, g.name]);
  return L[mode];
}

/* ---------- coleta ---------- */
async function refresh() {
  if (busy) return;
  busy = true;
  try {
    const r = await fetch("/api/snapshot", {headers: token ? {"X-Token": token} : {}});
    if (r.status === 401) throw new Error("Token inválido ou ausente. Abra a página com ?token=SEU_TOKEN.");
    if (!r.ok) throw new Error("A API respondeu HTTP " + r.status + ".");
    snap = await r.json();
    err = "";
  } catch (e) {
    err = "Não foi possível atualizar: " + e.message;
  } finally {
    busy = false;
  }
  render();
}

/* ---------- renderização ---------- */
function render() {
  const mode = $("color").value, showOff = $("showoff").checked, q = $("q").value.trim().toLowerCase();
  if (!snap) { $("alerts").innerHTML = err ? `<div class="al d">${esc(err)}</div>` : ""; return; }
  const S = byId();
  const A = snap.alerts;
  const cfIds = new Set(A.conflicts.flatMap(c => [...c.online, ...c.blocked]));
  const cfPorts = new Map(A.conflicts.map(c => [c.port, new Set([...c.online, ...c.blocked])]));
  const tcpOn = c => c.types.includes("tcp") && S[c.src]?.online && S[c.dst]?.online;
  const tcpIds = new Set(snap.connections.filter(tcpOn).flatMap(c => [c.src, c.dst]));

  $("host").innerHTML = `<div><b>${esc(snap.host.name)}</b> <span>${esc(snap.host.os)}</span></div><span>IP local ${esc(snap.host.ip)}${snap.host.cidr ? " · " + esc(snap.host.cidr) : ""}</span>`;
  $("legend").innerHTML = legendFor(mode).map(([t, n]) => `<span><i style="background:var(--bg-${t})"></i>${esc(n)}</span>`).join("");

  const cols = $("cols"); cols.innerHTML = "";
  cols.dataset.cards = "";
  let on = 0, off = 0, shown = 0;
  snap.services.forEach(s => s.online ? on++ : off++);
  snap.groups.forEach(g => {
    const col = document.createElement("div");
    col.className = "net";
    col.innerHTML = `<h3>${esc(g.name)}</h3><small>${esc(g.subtitle)}</small>`;
    snap.services.filter(s => s.group === g.id).forEach(s => {
      const hay = [s.id, s.origin, s.ip, s.kind, g.name, ...s.networks, ...s.ports.map(plabel)].join(" ").toLowerCase();
      if ((!s.online && !showOff) || (q && !hay.includes(q))) return;
      shown++;
      const card = document.createElement("div");
      card.className = "card" + (s.online ? "" : " off") + (selId === s.id ? " sel" : "") + (cfIds.has(s.id) ? " cf" : "");
      card.dataset.id = s.id;
      card.style.setProperty("--tint", `var(--bg-${tintOf(s, g, mode)})`);
      const chips = (s.ports.length ? s.ports : [{}]).map(p => {
        const cls = p.host && cfPorts.get(p.host)?.has(s.id) ? " conf" : s.online && tcpIds.has(s.id) && p.host ? " act" : !p.host && p.container ? " int" : "";
        const tip = !p.host && p.container ? ' title="Porta interna do container, não publicada no host"' : "";
        return `<span class="port${cls}"${tip}>${esc(plabel(p))}</span>`;
      }).join("");
      const metrics = s.online
        ? `<div class="met"><span>CPU ${Math.round(s.cpu)}%</span><span>${memTxt(s.mem_mb)}</span></div><div class="mbar"><i style="width:${Math.min(100, s.cpu)}%"></i></div><div class="met"><span>vol ${s.volumes.length}</span><span>ativo há ${since(s)}</span></div>`
        : `<div class="met"><span>${s.kind === "cadastro" ? "fora do ar há " : "parado há "}${since(s)}</span></div>`;
      card.innerHTML = `<div class="row"><span class="dot"></span><span class="n">${esc(s.id)}</span>${s.networks.length > 1 ? '<span class="tag">multi-rede</span>' : ""}</div><div class="sub">${esc(s.origin)} · ${esc(s.ip)}</div><div class="ports">${chips}</div>${metrics}`;
      card.onclick = () => { selId = s.id; render(); };
      col.appendChild(card);
    });
    cols.appendChild(col);
  });
  if (!shown) cols.innerHTML = '<div class="none">Nenhum serviço encontrado.</div>';

  $("n-on").textContent = on;
  $("n-off").textContent = off;
  $("n-con").textContent = snap.connections.filter(tcpOn).length;
  renderAlerts(S);
  renderHistory();
  if (selId && S[selId]) renderDetail(S[selId], S);
  $("ts").textContent = "atualizado às " + new Date(snap.generated_at * 1000).toLocaleTimeString("pt-BR");
  requestAnimationFrame(draw);
}

function renderAlerts() {
  const A = snap.alerts, out = [];
  const link = id => `<u data-s="${esc(id)}">${esc(id)}</u>`;
  if (err) out.push(["d", esc(err)]);
  A.conflicts.forEach(c => out.push(c.level === "conflict"
    ? ["d", `Conflito na porta ${c.port}: ${c.online.map(link).join(" e ")} usam a mesma porta do host.`]
    : ["w", `Porta ${c.port} ocupada por ${c.online.map(link).join(", ")}: ${c.blocked.map(link).join(", ")} não conseguiria subir.`]));
  if (A.down.length) out.push(["w", `Caíram nas últimas ${A.down_window_h} h: ${A.down.map(d => `${link(d.id)} (há ${ago(snap.generated_at - d.ts)})`).join(", ")}.`]);
  snap.warnings.forEach(w => out.push(["i", esc(w)]));
  $("alerts").innerHTML = out.map(([k, h]) => `<div class="al ${k}">${h}</div>`).join("");
  $("n-al").textContent = A.conflicts.length + A.down.length + (err ? 1 : 0);
  document.querySelectorAll(".al u").forEach(u => u.onclick = () => { selId = u.dataset.s; render(); });
}

function renderHistory() {
  $("hist").innerHTML = snap.history.length
    ? snap.history.map(e => `<div class="ev"><span class="k ${e.event}"></span>${esc(e.service)} ${e.event === "s" ? "subiu" : "caiu"}<span class="t">há ${ago(snap.generated_at - e.ts)}</span></div>`).join("")
    : '<div class="muted">Nenhum evento registrado ainda.</div>';
}

function renderDetail(s, S) {
  const T = {tcp: "TCP real", dep: "depends_on", net: "rede Docker"};
  const g = snap.groups.find(x => x.id === s.group);
  const cs = snap.connections.filter(c => c.src === s.id || c.dst === s.id).map(c => {
    const other = c.src === s.id ? "→ " + c.dst : "← " + c.src;
    const live = c.types.includes("tcp") ? (S[c.src]?.online && S[c.dst]?.online ? " ativa" : " sem tráfego") : "";
    return `${esc(other)} [${c.types.map(t => T[t]).join(", ")}]${live}`;
  });
  const hs = s.events.map(e => `${e.event === "s" ? "subiu" : "caiu"} há ${ago(snap.generated_at - e.ts)}`).join(" · ");
  $("det").innerHTML = `<b>${esc(s.id)}</b> — ${s.online ? "online" : "offline"}<br>` +
    `Tipo: ${esc(s.kind)} · Origem: ${esc(s.origin)} · IP: ${esc(s.ip)}<br>` +
    `Grupo: ${esc(g ? g.name : "—")}${s.networks.length > 1 ? " (também em " + esc(s.networks.filter(n => "net:" + n !== s.group).join(", ")) + ")" : ""} · Portas: ${esc(s.ports.map(plabel).join(", ") || "nenhuma")}<br>` +
    `CPU: ${Math.round(s.cpu)}% · Memória: ${Math.round(s.mem_mb)} MB<br>` +
    `Volumes: ${esc(s.volumes.join("; ") || "nenhum")}<br>` +
    `Conexões: ${cs.join(", ") || "nenhuma"}<br>Histórico: ${esc(hs || "sem eventos")}`;
}

/* ---------- linhas de conexão ---------- */
function draw() {
  const lg = $("lg"); lg.innerHTML = "";
  if (!snap) return;
  const S = byId(), w = $("wrap").getBoundingClientRect();
  $("lines").setAttribute("viewBox", `0 0 ${w.width} ${w.height}`);
  const cards = {};
  document.querySelectorAll(".card").forEach(c => { cards[c.dataset.id] = c; });
  snap.connections.forEach(c => {
    const a = cards[c.src], b = cards[c.dst];
    if (!a || !b) return;
    const bothOn = S[c.src].online && S[c.dst].online;
    let st = null;
    if (c.types.includes("tcp") && bothOn && $("f-tcp").checked) st = "tcp";
    else if (c.types.includes("dep") && $("f-dep").checked) st = "dep";
    else if (c.types.includes("net") && $("f-net").checked) st = "net";
    if (!st) return;
    const ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
    const ax = ra.left - w.left, ay = ra.top - w.top + ra.height / 2, bx = rb.left - w.left, by = rb.top - w.top + rb.height / 2;
    let x1, x2, d;
    if (Math.abs(ra.left - rb.left) < 10) {
      x1 = ax + ra.width; x2 = bx + rb.width;
      d = `M${x1} ${ay} C${x1 + 26} ${ay} ${x2 + 26} ${by} ${x2} ${by}`;
    } else if (ra.left < rb.left) {
      x1 = ax + ra.width; x2 = bx; const k = Math.max(24, (x2 - x1) / 2);
      d = `M${x1} ${ay} C${x1 + k} ${ay} ${x2 - k} ${by} ${x2} ${by}`;
    } else {
      x1 = ax; x2 = bx + rb.width; const k = Math.max(24, (x1 - x2) / 2);
      d = `M${x1} ${ay} C${x1 - k} ${ay} ${x2 + k} ${by} ${x2} ${by}`;
    }
    const p = document.createElementNS("http://www.w3.org/2000/svg", "path");
    p.setAttribute("d", d); p.setAttribute("fill", "none"); p.setAttribute("marker-end", "url(#ar)");
    if (st === "tcp") { p.setAttribute("class", "flow"); p.setAttribute("stroke", "#378ADD"); p.setAttribute("stroke-width", "1.5"); p.setAttribute("stroke-dasharray", "6 4"); }
    else if (st === "dep") { p.setAttribute("stroke", bothOn ? "#7F77DD" : "#888780"); p.setAttribute("stroke-width", "1.5"); p.setAttribute("stroke-dasharray", "10 3"); }
    else { p.setAttribute("stroke", "#888780"); p.setAttribute("stroke-width", "1"); p.setAttribute("stroke-dasharray", "2 4"); }
    lg.appendChild(p);
  });
}

/* ---------- controles ---------- */
function setAuto() {
  clearInterval(timer);
  const v = +$("auto").value;
  if (v) timer = setInterval(refresh, v * 1000);
}
[["auto", "5"], ["color", "tipo"]].forEach(([id, d]) => { $(id).value = store.get(id, d); });
[["showoff", "1"], ["f-tcp", "1"], ["f-dep", "1"], ["f-net", "0"]].forEach(([id, d]) => { $(id).checked = store.get(id, d) === "1"; });
$("btn").onclick = refresh;
$("auto").onchange = () => { store.set("auto", $("auto").value); setAuto(); };
$("color").onchange = () => { store.set("color", $("color").value); render(); };
["showoff", "f-tcp", "f-dep", "f-net"].forEach(id => { $(id).onchange = () => { store.set(id, $(id).checked ? "1" : "0"); render(); }; });
$("q").oninput = render;
window.addEventListener("resize", draw);
setAuto();
refresh();
