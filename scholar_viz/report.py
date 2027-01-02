"""Gerador do relatório HTML interativo e 100% autocontido (offline).

Inclui:
- Painel interativo com JavaScript vanilla e gráficos SVG nativos (zero CDN):
  - Filtros ao vivo (busca, faixa de anos, citações mínimas, tipo e chips)
  - KPIs principais + Índice h, i10 e taxa de coautoria recalculados em tempo real
  - Gráficos clicáveis com hover tooltips: Publicações/ano, Top Autores,
    Dispersão Citações × Ano, Top Periódicos, Palavras-chave e Rede de coautoria
    interativa (arrastar nós, destacar vizinhos, clicar para filtrar)
  - Tabela ordenável e pesquisável com preview de resumo e botão Copiar ABNT
  - Botão de alternância Claro / Escuro dentro do próprio HTML
- Regras @media print para exportação limpa em PDF
"""
import html
import json
import urllib.parse
from datetime import datetime

from . import visualize
from .visualize import (_fig_to_base64, chart_citations_world_map,
                        compute_stats, dark_mode_ativo, set_dark_mode)

_FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
    '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0%" stop-color="#1D4ED8"/><stop offset="100%" stop-color="#5B46E8"/>'
    '</linearGradient></defs>'
    '<rect x="2" y="2" width="96" height="96" rx="22" fill="url(#g)"/>'
    '<g transform="translate(50 50) scale(0.84) translate(-50 -50)" stroke-linecap="round">'
    '<path d="M16 55.5C16 52.8 18.1 51.3 20.6 52.3L47.4 63.8C48.2 64.2 48.6 64.9 48.6 65.8V77.2C48.6 79.3 46.5 80.5 44.6 79.6L19.6 68.4C17.4 67.4 16 65.2 16 62.8Z" fill="#fff"/>'
    '<path d="M84 55.5C84 52.8 81.9 51.3 79.4 52.3L52.6 63.8C51.8 64.2 51.4 64.9 51.4 65.8V77.2C51.4 79.3 53.5 80.5 55.4 79.6L80.4 68.4C82.6 67.4 84 65.2 84 62.8Z" fill="#E0E7FF"/>'
    '<line x1="29" y1="36.5" x2="50" y2="23.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="71" y1="36.5" x2="50" y2="23.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="29" y1="36.5" x2="50" y2="49.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="71" y1="36.5" x2="50" y2="49.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<circle cx="29" cy="36.5" r="6.2" fill="#38BDF8"/>'
    '<circle cx="71" cy="36.5" r="6.2" fill="#C4B5FD"/>'
    '<circle cx="50" cy="49.5" r="5.6" fill="#fff"/>'
    '<circle cx="50" cy="23.5" r="7.4" fill="#FBBF24"/>'
    '</g></svg>'
)

_LOGO_HEADER_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="44" height="44" aria-hidden="true">'
    '<g stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M16 55.5C16 52.8 18.1 51.3 20.6 52.3L47.4 63.8C48.2 64.2 48.6 64.9 48.6 65.8V77.2C48.6 79.3 46.5 80.5 44.6 79.6L19.6 68.4C17.4 67.4 16 65.2 16 62.8Z" fill="#FFFFFF"/>'
    '<path d="M84 55.5C84 52.8 81.9 51.3 79.4 52.3L52.6 63.8C51.8 64.2 51.4 64.9 51.4 65.8V77.2C51.4 79.3 53.5 80.5 55.4 79.6L80.4 68.4C82.6 67.4 84 65.2 84 62.8Z" fill="#E0E7FF"/>'
    '<line x1="29" y1="36.5" x2="50" y2="23.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="71" y1="36.5" x2="50" y2="23.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="29" y1="36.5" x2="50" y2="49.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="71" y1="36.5" x2="50" y2="49.5" stroke="#E0E7FF" stroke-width="3.8"/>'
    '<line x1="50" y1="23.5" x2="50" y2="49.5" stroke="#E0E7FF" stroke-width="3.0"/>'
    '<circle cx="50" cy="23.5" r="11.2" fill="none" stroke="#FCD34D" stroke-width="2.2" opacity="0.5"/>'
    '<circle cx="29" cy="36.5" r="6.2" fill="#38BDF8"/>'
    '<circle cx="71" cy="36.5" r="6.2" fill="#C4B5FD"/>'
    '<circle cx="50" cy="49.5" r="5.6" fill="#FFFFFF"/>'
    '<circle cx="50" cy="23.5" r="7.4" fill="#FBBF24"/>'
    '</g></svg>'
)

_CSS = """
:root {
  --bg: #F4F6FA; --card: #FFFFFF; --txt: #0F172A; --muted: #475569;
  --line: #DCE3EE; --pri: #1D4ED8; --sec: #5B46E8; --cyan: #0EA5E9;
  --amber: #D97706; --teal: #0D9488; --hover: #EFF6FF; --zebra: #F8FAFC;
}
body.dark {
  --bg: #0B1221; --card: #131D31; --txt: #F1F5F9; --muted: #94A3B8;
  --line: #24324D; --pri: #3B82F6; --sec: #818CF8; --cyan: #38BDF8;
  --amber: #F59E0B; --teal: #14B8A6; --hover: #1E293B; --zebra: #0F172A;
}
* { box-sizing: border-box; }
body {
  font-family: 'Plus Jakarta Sans', 'DM Sans', 'Segoe UI', Arial, sans-serif;
  margin: 0; background: var(--bg); color: var(--txt); line-height: 1.45;
  transition: background .2s, color .2s;
}
header {
  background: linear-gradient(135deg, #1D4ED8 0%, #3B47E0 56%, #5B46E8 100%);
  color: #FFFFFF; padding: 22px 24px; border-bottom: 1px solid rgba(255,255,255,0.16);
}
.head-inner {
  max-width: 1180px; margin: 0 auto;
  display: flex; align-items: center; justify-content: space-between; gap: 16px;
}
.brand-row { display: flex; align-items: center; gap: 14px; }
header h1 { margin: 0 0 5px; font-size: 24px; letter-spacing: -0.4px; }
header h1 span { font-weight: 400; color: #BAE6FD; }
.tagline-pill {
  display: inline-block; background: #0F296E; border: 1px solid #60A5FA;
  color: #FFFFFF; font-size: 12px; font-weight: 600;
  padding: 3px 10px; border-radius: 7px;
}
.theme-btn {
  width: 42px; height: 42px; border-radius: 8px; cursor: pointer;
  background: #1E3A8A; border: 1px solid #93C5FD; color: #FFFFFF;
  display: grid; place-items: center; font-size: 18px;
}
.theme-btn:hover { background: #2563EB; }
main { max-width: 1180px; margin: 0 auto; padding: 20px 24px 32px; }
.filter-bar {
  background: var(--card); border: 1px solid var(--line); border-radius: 12px;
  padding: 12px 14px; margin-bottom: 14px;
  display: flex; flex-wrap: wrap; gap: 10px; align-items: end;
}
.f-group { display: flex; flex-direction: column; gap: 3px; min-width: 110px; }
.f-group.grow { flex: 1; min-width: 210px; }
.f-group label { font-size: 10.5px; color: var(--muted); font-weight: 700; text-transform: uppercase; letter-spacing: .3px; }
.f-group input, .f-group select {
  background: var(--bg); color: var(--txt); border: 1px solid var(--line);
  border-radius: 7px; padding: 6px 9px; font-size: 13px;
}
.btn-reset {
  background: transparent; color: var(--pri); border: 1px solid var(--pri);
  border-radius: 7px; padding: 6px 12px; font-size: 12.5px; font-weight: 700; cursor: pointer;
}
.btn-reset:hover { background: var(--hover); }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; min-height: 8px; }
.chip {
  background: var(--card); color: var(--pri); border: 1px solid var(--pri);
  border-radius: 999px; padding: 3px 10px; font-size: 12px; font-weight: 700; cursor: pointer;
}
.cards {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(136px, 1fr));
  gap: 10px; margin-bottom: 16px;
}
.card {
  background: var(--card); border: 1px solid var(--line); border-radius: 12px;
  padding: 12px 14px; border-top: 3px solid var(--pri);
}
.card.c-cyan { border-top-color: var(--cyan); }
.card.c-indigo { border-top-color: var(--sec); }
.card.c-amber { border-top-color: var(--amber); }
.card.c-teal { border-top-color: var(--teal); }
.card .numero { font-size: 20px; font-weight: 800; color: var(--pri); white-space: nowrap; }
.card.c-cyan .numero { color: var(--cyan); }
.card.c-indigo .numero { color: var(--sec); }
.card.c-amber .numero { color: var(--amber); }
.card.c-teal .numero { color: var(--teal); }
.card .rotulo { font-size: 10px; color: var(--muted); text-transform: uppercase; letter-spacing: .4px; font-weight: 700; margin-top: 2px; }
.grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
@media (max-width: 860px) { .grid-2 { grid-template-columns: 1fr; } }
section {
  background: var(--card); border: 1px solid var(--line); border-radius: 12px;
  padding: 16px 18px; margin-bottom: 16px;
}
section h2 {
  margin: 0 0 10px; font-size: 15.5px; color: var(--txt);
  padding-bottom: 7px; border-bottom: 1px solid var(--line);
  display: flex; justify-content: space-between; align-items: center;
}
section h2 small { font-weight: 500; font-size: 11px; color: var(--muted); }
svg.chart { width: 100%; height: auto; display: block; overflow: visible; }
.bar-hit { cursor: pointer; transition: opacity .15s; }
.bar-hit:hover { opacity: .8; }
.kw-cloud { display: flex; flex-wrap: wrap; gap: 7px; padding: 6px 0; }
.kw-chip {
  background: var(--bg); color: var(--txt); border: 1px solid var(--line);
  border-radius: 999px; padding: 4px 10px; cursor: pointer; font-weight: 600;
}
.kw-chip:hover { border-color: var(--pri); color: var(--pri); }
table { width: 100%; border-collapse: collapse; font-size: 12.8px; }
th, td { text-align: left; padding: 8px 9px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { background: var(--bg); color: var(--muted); font-weight: 700; font-size: 11.5px; cursor: pointer; user-select: none; }
tbody tr:nth-child(even) td { background: var(--zebra); }
tbody tr:hover td { background: var(--hover); }
.copy-btn {
  background: var(--bg); color: var(--pri); border: 1px solid var(--line);
  border-radius: 6px; padding: 3px 7px; font-size: 11px; font-weight: 700; cursor: pointer;
}
.copy-btn:hover { border-color: var(--pri); }
.ai-box {
  margin-top: 12px; padding: 10px 12px; border-radius: 9px;
  background: var(--bg); border: 1px solid var(--line);
}
.ai-head {
  display: flex; justify-content: space-between; align-items: center;
  gap: 8px; margin-bottom: 5px; flex-wrap: wrap;
}
.ai-label { font-size: 11.5px; font-weight: 800; color: var(--pri); }
.ai-label small { font-weight: 600; color: var(--muted); margin-left: 5px; }
.ai-text {
  margin: 0; font-size: 12.8px; color: var(--txt); line-height: 1.48;
  white-space: pre-wrap;
}
.ai-text.clamped {
  display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical;
  overflow: hidden;
}
.ai-more {
  margin-top: 5px; padding: 0; border: 0; background: transparent;
  color: var(--pri); font-size: 11.5px; font-weight: 700; cursor: pointer;
}
.ai-more:hover { text-decoration: underline; }
#tooltip {
  position: fixed; pointer-events: none; z-index: 999; display: none;
  background: #0F172A; color: #F8FAFC; border: 1px solid #38BDF8;
  border-radius: 8px; padding: 7px 10px; font-size: 12px; max-width: 300px;
  box-shadow: 0 8px 20px rgba(0,0,0,.28); line-height: 1.35;
}
footer { text-align: center; color: var(--muted); font-size: 12px; padding: 14px 16px 26px; }
@media print {
  body { background: #FFF; color: #0F172A; }
  .filter-bar, .theme-btn, .copy-btn, .ai-more, #tooltip { display: none !important; }
  .ai-text.clamped { display: block !important; overflow: visible !important; -webkit-line-clamp: unset !important; }
  .card, section { break-inside: avoid; page-break-inside: avoid; }
  header { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
}
"""

_JS = r"""
const ALL_REFS = __DATA_JSON__;
const AI_ANALYSES = __AI_JSON__;
const state = { q: '', yMin: '', yMax: '', citMin: '', tipo: '', author: '', year: '', venue: '', kw: '', sortCol: 'year', sortRev: true };

const norm = s => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const esc = s => String(s || '').replace(/[&<>"']/g, m => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));

const tip = document.getElementById('tooltip');
function showTip(ev, html) {
  tip.innerHTML = html; tip.style.display = 'block';
  const x = Math.min(ev.clientX + 14, window.innerWidth - 315);
  const y = Math.min(ev.clientY + 14, window.innerHeight - 120);
  tip.style.left = x + 'px'; tip.style.top = y + 'px';
}
function hideTip() { tip.style.display = 'none'; }

function filterRefs() {
  const nq = norm(state.q), na = norm(state.author), nv = norm(state.venue), nkw = norm(state.kw);
  return ALL_REFS.filter(r => {
    if (nq && !norm(r.title + ' ' + r.authors.join(' ') + ' ' + r.venue + ' ' + (r.abstract || '')).includes(nq)) return false;
    if (state.yMin && (!r.year || r.year < Number(state.yMin))) return false;
    if (state.yMax && (!r.year || r.year > Number(state.yMax))) return false;
    if (state.year && r.year !== Number(state.year)) return false;
    if (state.citMin && (r.citations == null || r.citations < Number(state.citMin))) return false;
    if (state.tipo && r.doc_type !== state.tipo) return false;
    if (na && !r.authors.some(a => norm(a).includes(na))) return false;
    if (nv && norm(r.venue) !== nv) return false;
    if (nkw && !norm((r.keywords || []).join(' ') + ' ' + r.title + ' ' + (r.abstract || '')).includes(nkw)) return false;
    return true;
  });
}

function calcStats(refs) {
  const years = refs.map(r => r.year).filter(Boolean);
  const cits = refs.map(r => r.citations).filter(c => c != null);
  const authors = new Set(); refs.forEach(r => r.authors.forEach(a => authors.add(a)));
  const sortedC = [...cits].sort((a, b) => b - a);
  let h = 0; sortedC.forEach((c, i) => { if (c >= i + 1) h = i + 1; });
  const i10 = cits.filter(c => c >= 10).length;
  const coaut = refs.length ? (100 * refs.filter(r => r.authors.length >= 2).length / refs.length).toFixed(1) : '0.0';
  return {
    total: refs.length,
    authors: authors.size,
    period: years.length ? `${Math.min(...years)}-${Math.max(...years)}` : '-',
    citSum: cits.length ? cits.reduce((a, b) => a + b, 0) : '-',
    citAvg: cits.length ? (cits.reduce((a, b) => a + b, 0) / cits.length).toFixed(1) : '-',
    h: cits.length ? h : '-',
    i10: cits.length ? i10 : '-',
    coaut: coaut + '%',
  };
}

function renderKPIs(refs) {
  const s = calcStats(refs);
  const items = [
    ['Referências', s.total, ''],
    ['Autores', s.authors, 'c-cyan'],
    ['Período', s.period, 'c-indigo'],
    ['Citações', s.citSum, 'c-amber'],
    ['Média cit.', s.citAvg, 'c-teal'],
    ['Índice h', s.h, 'c-indigo'],
    ['i10', s.i10, 'c-cyan'],
    ['Coautoria', s.coaut, 'c-teal'],
  ];
  document.getElementById('kpis').innerHTML = items.map(([lbl, num, cls]) =>
    `<div class="card ${cls}"><div class="numero">${esc(num)}</div><div class="rotulo">${esc(lbl)}</div></div>`
  ).join('');
}

function renderChips() {
  const box = document.getElementById('chips');
  const active = [];
  if (state.year) active.push(['year', `Ano: ${state.year}`]);
  if (state.author) active.push(['author', `Autor: ${state.author}`]);
  if (state.venue) active.push(['venue', `Veículo: ${state.venue}`]);
  if (state.kw) active.push(['kw', `Termo: ${state.kw}`]);
  if (state.tipo) active.push(['tipo', `Tipo: ${state.tipo}`]);
  box.innerHTML = active.map(([k, txt]) =>
    `<button class="chip" data-clear="${k}">${esc(txt)} ×</button>`
  ).join('');
  box.querySelectorAll('[data-clear]').forEach(btn => {
    btn.onclick = () => { state[btn.dataset.clear] = ''; render(); };
  });
}

function svgEl(tag, attrs = {}) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  return el;
}

function renderYearChart(refs) {
  const host = document.getElementById('chart-year'); host.innerHTML = '';
  const map = new Map();
  refs.forEach(r => { if (r.year) map.set(r.year, (map.get(r.year) || 0) + 1); });
  if (!map.size) { host.innerHTML = '<small>Sem anos disponíveis.</small>'; return; }
  const data = [...map.entries()].sort((a, b) => a[0] - b[0]);
  const maxV = Math.max(...data.map(d => d[1]));
  const W = 540, H = 220, padL = 36, padR = 14, padT = 16, padB = 34;
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart' });
  const bw = (W - padL - padR) / data.length;
  data.forEach(([yr, cnt], i) => {
    const bh = ((H - padT - padB) * cnt) / (maxV || 1);
    const x = padL + i * bw + bw * 0.16;
    const y = H - padB - bh;
    const col = cnt === maxV && data.length > 1 ? 'var(--amber)' : 'var(--pri)';
    const rect = svgEl('rect', { x, y, width: Math.max(bw * 0.68, 6), height: bh, rx: 4, fill: col, class: 'bar-hit' });
    rect.onmousemove = ev => showTip(ev, `<b>${yr}</b><br>${cnt} publicação(ões)<br><i>Clique para filtrar</i>`);
    rect.onmouseleave = hideTip;
    rect.onclick = () => { state.year = (state.year == yr ? '' : String(yr)); render(); };
    svg.appendChild(rect);
    const lbl = svgEl('text', { x: x + bw * 0.34, y: y - 4, 'text-anchor': 'middle', 'font-size': '10', fill: 'var(--txt)', 'font-weight': '700' });
    lbl.textContent = cnt; svg.appendChild(lbl);
    const xl = svgEl('text', { x: x + bw * 0.34, y: H - 14, 'text-anchor': 'middle', 'font-size': '10', fill: 'var(--muted)' });
    xl.textContent = yr; svg.appendChild(xl);
  });
  host.appendChild(svg);
}

function renderBarH(hostId, entries, filterKey, colorVar = 'var(--pri)') {
  const host = document.getElementById(hostId); host.innerHTML = '';
  if (!entries.length) { host.innerHTML = '<small>Sem dados suficientes.</small>'; return; }
  const maxV = Math.max(...entries.map(d => d[1])) || 1;
  const rowH = 26, W = 540, labelW = 190, padR = 46;
  const H = Math.max(90, entries.length * rowH + 14);
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart' });
  entries.forEach(([name, cnt], i) => {
    const y = i * rowH + 8;
    const bw = ((W - labelW - padR) * cnt) / maxV;
    const short = name.length > 27 ? name.slice(0, 26) + '…' : name;
    const tl = svgEl('text', { x: labelW - 8, y: y + 14, 'text-anchor': 'end', 'font-size': '11', fill: 'var(--txt)' });
    tl.textContent = short; svg.appendChild(tl);
    const rect = svgEl('rect', { x: labelW, y: y + 2, width: Math.max(bw, 4), height: 17, rx: 4, fill: i === 0 && filterKey === 'venue' ? 'var(--amber)' : colorVar, class: 'bar-hit' });
    rect.onmousemove = ev => showTip(ev, `<b>${esc(name)}</b><br>${cnt} ocorrência(s)<br><i>Clique para filtrar</i>`);
    rect.onmouseleave = hideTip;
    rect.onclick = () => { state[filterKey] = (state[filterKey] === name ? '' : name); render(); };
    svg.appendChild(rect);
    const vl = svgEl('text', { x: labelW + bw + 6, y: y + 14, 'font-size': '10.5', fill: 'var(--muted)', 'font-weight': '700' });
    vl.textContent = cnt; svg.appendChild(vl);
  });
  host.appendChild(svg);
}

function renderScatter(refs) {
  const host = document.getElementById('chart-scatter'); host.innerHTML = '';
  const pts = refs.filter(r => r.year != null && r.citations != null);
  if (!pts.length) { host.innerHTML = '<small>Sem dados de citações + ano.</small>'; return; }
  const W = 540, H = 240, padL = 44, padR = 20, padT = 16, padB = 34;
  const minY = Math.min(...pts.map(p => p.year)), maxY = Math.max(...pts.map(p => p.year));
  const maxC = Math.max(...pts.map(p => p.citations)) || 1;
  const spanY = (maxY - minY) || 1;
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart' });
  pts.forEach(r => {
    const cx = padL + ((r.year - minY) / spanY) * (W - padL - padR);
    const cy = (H - padB) - (r.citations / maxC) * (H - padT - padB);
    const rad = 5 + 11 * Math.sqrt(r.citations / maxC);
    const col = r.citations >= maxC * 0.45 ? 'var(--amber)' : 'var(--cyan)';
    const c = svgEl('circle', { cx, cy, r: rad, fill: col, 'fill-opacity': '0.78', stroke: '#FFF', 'stroke-width': '1.2', class: 'bar-hit' });
    c.onmousemove = ev => showTip(ev, `<b>${esc(r.title)}</b><br>${esc(r.authors.slice(0,2).join(', '))} · ${r.year}<br><b>${r.citations} citações</b>`);
    c.onmouseleave = hideTip;
    svg.appendChild(c);
  });
  const axX = svgEl('text', { x: W / 2, y: H - 8, 'text-anchor': 'middle', 'font-size': '10.5', fill: 'var(--muted)' });
  axX.textContent = `${minY} - ${maxY}`; svg.appendChild(axX);
  const axY = svgEl('text', { x: 8, y: padT + 6, 'font-size': '10', fill: 'var(--muted)' });
  axY.textContent = `${maxC} cit.`; svg.appendChild(axY);
  host.appendChild(svg);
}

function renderKeywords(refs) {
  const host = document.getElementById('chart-kw'); host.innerHTML = '';
  const freq = new Map();
  refs.forEach(r => {
    const terms = (r.keywords && r.keywords.length) ? r.keywords : (r.title.match(/[A-Za-zÀ-ÿ]{4,}/g) || []);
    terms.forEach(t => {
      const k = t.toLowerCase();
      if (['para','como','mais','sobre','entre','with','from','that','this','study'].includes(k)) return;
      freq.set(k, (freq.get(k) || 0) + 1);
    });
  });
  const top = [...freq.entries()].sort((a, b) => b[1] - a[1]).slice(0, 26);
  const maxV = top.length ? top[0][1] : 1;
  host.innerHTML = top.map(([k, v]) => {
    const fs = (11.5 + 8 * (v / maxV)).toFixed(1);
    return `<button class="kw-chip" style="font-size:${fs}px" data-kw="${esc(k)}">${esc(k)} <small>(${v})</small></button>`;
  }).join('') || '<small>Sem termos.</small>';
  host.querySelectorAll('[data-kw]').forEach(btn => {
    btn.onclick = () => { state.kw = (state.kw === btn.dataset.kw ? '' : btn.dataset.kw); render(); };
  });
}

function renderNetwork(refs) {
  const host = document.getElementById('chart-net'); host.innerHTML = '';
  const deg = new Map(), edges = new Map(), cit = new Map();
  refs.forEach(r => {
    r.authors.forEach(a => {
      deg.set(a, (deg.get(a) || 0) + 1);
      if (r.citations) cit.set(a, (cit.get(a) || 0) + r.citations);
    });
    for (let i = 0; i < r.authors.length; i++) {
      for (let j = i + 1; j < r.authors.length; j++) {
        const key = [r.authors[i], r.authors[j]].sort().join('|||');
        edges.set(key, (edges.get(key) || 0) + 1);
      }
    }
  });
  const topNodes = [...deg.entries()].sort((a, b) => b[1] - a[1]).slice(0, 14).map(d => d[0]);
  const nodeSet = new Set(topNodes);
  const subEdges = [...edges.entries()].filter(([k]) => { const [a,b] = k.split('|||'); return nodeSet.has(a) && nodeSet.has(b); });
  if (topNodes.length < 2 || !subEdges.length) { host.innerHTML = '<small>Sem coautorias suficientes no recorte atual.</small>'; return; }

  const W = 760, H = 360, cx = W / 2, cy = H / 2, R = 128;
  const pos = {};
  topNodes.forEach((n, i) => {
    const ang = (2 * Math.PI * i) / topNodes.length - Math.PI / 2;
    pos[n] = { x: cx + Math.cos(ang) * R, y: cy + Math.sin(ang) * (R * 0.85) };
  });
  const maxC = Math.max(...topNodes.map(n => cit.get(n) || deg.get(n))) || 1;
  const svg = svgEl('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart' });
  const lineEls = [];
  subEdges.forEach(([k, w]) => {
    const [a, b] = k.split('|||');
    const l = svgEl('line', {
      x1: pos[a].x, y1: pos[a].y, x2: pos[b].x, y2: pos[b].y,
      stroke: 'var(--muted)', 'stroke-opacity': '0.55', 'stroke-width': 1 + Math.min(w, 5)
    });
    lineEls.push([a, b, l]); svg.appendChild(l);
  });
  const palette = ['var(--pri)', 'var(--cyan)', 'var(--sec)', 'var(--teal)'];
  const lead = topNodes.reduce((a, b) => ((cit.get(b)||deg.get(b)) > (cit.get(a)||deg.get(a)) ? b : a));
  topNodes.forEach((n, i) => {
    const score = cit.get(n) || deg.get(n);
    const rad = 14 + 18 * (score / maxC);
    const g = svgEl('g', { style: 'cursor:pointer' });
    const c = svgEl('circle', {
      cx: pos[n].x, cy: pos[n].y, r: rad,
      fill: n === lead ? 'var(--amber)' : palette[i % palette.length],
      stroke: 'var(--card)', 'stroke-width': '2'
    });
    const t = svgEl('text', {
      x: pos[n].x, y: pos[n].y + rad + 12, 'text-anchor': 'middle',
      'font-size': '10.5', fill: 'var(--txt)', 'font-weight': '700'
    });
    t.textContent = n.split(' ').slice(-1)[0];
    g.appendChild(c); g.appendChild(t);
    g.onmousemove = ev => {
      lineEls.forEach(([a, b, l]) => {
        const hit = (a === n || b === n);
        l.setAttribute('stroke', hit ? 'var(--cyan)' : 'var(--line)');
        l.setAttribute('stroke-opacity', hit ? '1' : '0.25');
      });
      showTip(ev, `<b>${esc(n)}</b><br>${deg.get(n)} pub. · ${cit.get(n) || 0} citações<br><i>Clique para filtrar</i>`);
    };
    g.onmouseleave = () => {
      hideTip();
      lineEls.forEach(([,,l]) => { l.setAttribute('stroke', 'var(--muted)'); l.setAttribute('stroke-opacity', '0.55'); });
    };
    g.onclick = () => { state.author = (state.author === n ? '' : n); render(); };
    svg.appendChild(g);
  });
  host.appendChild(svg);
}

function renderTable(refs) {
  const col = state.sortCol;
  const sorted = [...refs].sort((a, b) => {
    let va = a[col], vb = b[col];
    if (col === 'authors') { va = a.authors.join(', '); vb = b.authors.join(', '); }
    if (typeof va === 'number' || typeof vb === 'number') return (state.sortRev ? -1 : 1) * ((va ?? -1) - (vb ?? -1));
    return (state.sortRev ? -1 : 1) * norm(String(va || '')).localeCompare(norm(String(vb || '')));
  });
  document.getElementById('tbl-body').innerHTML = sorted.map((r, i) => {
    const abnt = `${r.authors.map(a => a.split(' ').slice(-1)[0].toUpperCase() + ', ' + a.split(' ').slice(0,-1).join(' ')).join('; ')}. ${r.title}. ${r.venue ? r.venue + ', ' : ''}${r.year || 's.d.'}.`;
    const link = r.doi ? `https://doi.org/${r.doi}` : r.url;
    return `<tr>
      <td><b>${link ? `<a href="${esc(link)}" target="_blank" style="color:var(--pri)">${esc(r.title)}</a>` : esc(r.title)}</b>${r.abstract ? `<br><small style="color:var(--muted)">${esc(r.abstract.slice(0,180))}${r.abstract.length>180?'…':''}</small>` : ''}</td>
      <td>${esc(r.authors.join(', '))}</td>
      <td>${esc(r.year || '')}</td>
      <td>${esc(r.venue)}</td>
      <td><b>${esc(r.citations ?? '')}</b></td>
      <td><button class="copy-btn" data-abnt="${esc(abnt)}">ABNT</button></td>
    </tr>`;
  }).join('');
  document.querySelectorAll('.copy-btn').forEach(btn => {
    btn.onclick = () => {
      navigator.clipboard?.writeText(btn.dataset.abnt);
      btn.textContent = 'Copiado!'; setTimeout(() => btn.textContent = 'ABNT', 1200);
    };
  });
}

function render() {
  const refs = filterRefs();
  renderKPIs(refs);
  renderChips();
  renderYearChart(refs);
  const aMap = new Map(), vMap = new Map();
  refs.forEach(r => {
    r.authors.forEach(a => aMap.set(a, (aMap.get(a) || 0) + 1));
    if (r.venue) vMap.set(r.venue, (vMap.get(r.venue) || 0) + 1);
  });
  renderBarH('chart-authors', [...aMap.entries()].sort((a,b)=>b[1]-a[1]).slice(0,10), 'author', 'var(--pri)');
  renderBarH('chart-venues', [...vMap.entries()].sort((a,b)=>b[1]-a[1]).slice(0,10), 'venue', 'var(--sec)');
  renderScatter(refs);
  renderKeywords(refs);
  renderNetwork(refs);
  renderTable(refs);
}

// Popular select de tipos
const tipos = [...new Set(ALL_REFS.map(r => r.doc_type).filter(Boolean))].sort();
document.getElementById('f-tipo').innerHTML = '<option value="">Todos</option>' + tipos.map(t => `<option>${esc(t)}</option>`).join('');

document.getElementById('f-q').oninput = e => { state.q = e.target.value; render(); };
document.getElementById('f-ymin').oninput = e => { state.yMin = e.target.value; render(); };
document.getElementById('f-ymax').oninput = e => { state.yMax = e.target.value; render(); };
document.getElementById('f-cmin').oninput = e => { state.citMin = e.target.value; render(); };
document.getElementById('f-tipo').onchange = e => { state.tipo = e.target.value; render(); };
document.getElementById('btn-reset').onclick = () => {
  Object.assign(state, { q:'', yMin:'', yMax:'', citMin:'', tipo:'', author:'', year:'', venue:'', kw:'' });
  ['f-q','f-ymin','f-ymax','f-cmin','f-tipo'].forEach(id => document.getElementById(id).value = '');
  render();
};
document.querySelectorAll('th[data-sort]').forEach(th => {
  th.onclick = () => {
    const col = th.dataset.sort;
    state.sortRev = (state.sortCol === col) ? !state.sortRev : (col === 'year' || col === 'citations');
    state.sortCol = col; render();
  };
});
document.getElementById('theme-btn').onclick = () => {
  document.body.classList.toggle('dark');
  document.getElementById('theme-btn').textContent = document.body.classList.contains('dark') ? '☀' : '☾';
};

function copyTextSafe(text, btn, oldLabel) {
  const done = () => {
    btn.textContent = 'Copiado!';
    setTimeout(() => btn.textContent = oldLabel, 1300);
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done));
  } else {
    fallbackCopy(text, done);
  }
}
function fallbackCopy(text, cb) {
  const ta = document.createElement('textarea');
  ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
  document.body.appendChild(ta); ta.select();
  try { document.execCommand('copy'); } catch (e) {}
  document.body.removeChild(ta); cb();
}

function makeAiCardHtml(slug, extraTitle) {
  const entry = AI_ANALYSES[slug];
  if (!entry || !entry.text) return '';
  const meta = [entry.provider_label || entry.provider || 'IA', entry.model || ''].filter(Boolean).join(' · ');
  const heading = extraTitle ? `Análise por IA: ${esc(extraTitle)}` : 'Análise por IA';
  return `<div class="ai-box" data-ai-slug="${esc(slug)}">
    <div class="ai-head">
      <span class="ai-label">${heading} <small>${esc(meta)}</small></span>
      <button class="copy-btn ai-copy" type="button">Copiar texto</button>
    </div>
    <p class="ai-text clamped">${esc(entry.text)}</p>
    <button class="ai-more" type="button" style="display:none">Leia mais</button>
  </div>`;
}

function mountAiCards() {
  const mapped = new Set([
    'publicacoes_por_ano', 'citacoes_vs_ano', 'autores_mais_publicados',
    'periodicos_e_eventos', 'nuvem_de_palavras', 'rede_de_coautoria',
    'mapa_citacoes_pais'
  ]);
  document.querySelectorAll('[data-ai-slot]').forEach(slot => {
    slot.innerHTML = makeAiCardHtml(slot.dataset.aiSlot);
  });
  const extrasHost = document.getElementById('extra-ai-section');
  const extrasList = document.getElementById('extra-ai-list');
  const extraTitles = {
    termos_frequentes: 'Termos frequentes',
    mais_citadas: 'Mais citadas',
    autores_mais_citados: 'Autores mais citados',
    citacoes_por_ano: 'Citações por ano',
    citacoes_por_pais: 'Citações por país',
    termos_mais_citados: 'Termos mais citados',
    evolucao_tematica: 'Evolução temática por ano',
    heatmap_autor_ano: 'Heatmap Autor × Ano',
    lei_de_bradford: 'Lei de Bradford',
    lei_de_lotka: 'Lei de Lotka',
    coocorrencia_palavras: 'Coocorrência de palavras-chave',
    nuvem_comparativa: 'Nuvem comparativa de períodos'
  };
  const extraHtml = Object.keys(AI_ANALYSES)
    .filter(slug => !mapped.has(slug) && AI_ANALYSES[slug] && AI_ANALYSES[slug].text)
    .map(slug => makeAiCardHtml(slug, extraTitles[slug] || slug))
    .join('');
  if (extraHtml) {
    extrasHost.style.display = 'block';
    extrasList.innerHTML = extraHtml;
  } else {
    extrasHost.style.display = 'none';
  }
  document.querySelectorAll('.ai-box').forEach(box => {
    const slug = box.dataset.aiSlug;
    const textEl = box.querySelector('.ai-text');
    const moreBtn = box.querySelector('.ai-more');
    const copyBtn = box.querySelector('.ai-copy');
    const raw = (AI_ANALYSES[slug] && AI_ANALYSES[slug].text) || '';
    if (copyBtn) copyBtn.onclick = () => copyTextSafe(raw, copyBtn, 'Copiar texto');
    if (textEl && moreBtn) {
      requestAnimationFrame(() => {
        if (textEl.scrollHeight > textEl.clientHeight + 2) {
          moreBtn.style.display = 'inline-block';
          moreBtn.onclick = () => {
            const clamped = textEl.classList.toggle('clamped');
            moreBtn.textContent = clamped ? 'Leia mais' : 'Mostrar menos';
          };
        }
      });
    }
  });
}

mountAiCards();
render();
"""


def _serialize_refs(refs: list) -> str:
    payload = []
    for r in refs:
        payload.append({
            "title": r.title,
            "authors": list(r.authors),
            "year": r.year,
            "venue": r.venue,
            "institution": r.institution,
            "citations": r.citations,
            "keywords": list(r.keywords),
            "doi": getattr(r, "doi", ""),
            "url": getattr(r, "url", ""),
            "abstract": getattr(r, "abstract", ""),
            "doc_type": getattr(r, "doc_type", ""),
            "language": getattr(r, "language", ""),
        })
    return json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")


def generate_report(refs: list, output_path: str, source_name: str = "",
                    ai_analyses: dict | None = None, include_ai: bool = True) -> str:
    """Gera o relatório HTML interativo autocontido (100% offline) e retorna o caminho."""
    stats = compute_stats(refs)
    sub = f"Fonte: {source_name} · " if source_name else ""
    sub += f"Gerado em {datetime.now().strftime('%d/%m/%Y %H:%M')} · {stats['total']} referência(s)"
    favicon_uri = "data:image/svg+xml," + urllib.parse.quote(_FAVICON_SVG)
    ai_payload = {}
    if include_ai and ai_analyses:
        for slug, entry in ai_analyses.items():
            if isinstance(entry, dict) and entry.get("text"):
                ai_payload[slug] = {
                    "text": entry.get("text", ""),
                    "provider": entry.get("provider", ""),
                    "provider_label": entry.get("provider_label", ""),
                    "model": entry.get("model", ""),
                }
    ai_json = json.dumps(ai_payload, ensure_ascii=False).replace("</", "<\\/")
    js_code = _JS.replace("__DATA_JSON__", _serialize_refs(refs)).replace("__AI_JSON__", ai_json)

    # Mapa-múndi Equal Earth embutido em base64 (100% offline) quando houver países identificados
    world_map_section = ""
    prev_dark = dark_mode_ativo()
    try:
        set_dark_mode(False)
        fig_map = chart_citations_world_map(refs)
        if fig_map is not None:
            map_b64 = _fig_to_base64(fig_map)
            world_map_section = (
                '<section><h2>Mapa de citações por país '
                '<small>projeção Equal Earth (Terra Igual)</small></h2>'
                f'<img src="data:image/png;base64,{map_b64}" alt="Mapa de citações por país (Equal Earth)" '
                'style="width:100%;height:auto;border-radius:10px">'
                '<div data-ai-slot="mapa_citacoes_pais"></div></section>'
            )
    finally:
        set_dark_mode(prev_dark)

    doc = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Scholar Viz · Relatório Interativo</title>
<link rel="icon" type="image/svg+xml" href="{favicon_uri}">
<style>{_CSS}</style>
</head>
<body>
<header>
  <div class="head-inner">
    <div class="brand-row">
      {_LOGO_HEADER_SVG}
      <div>
        <h1>Scholar <span>Viz</span></h1>
        <div class="tagline-pill">{html.escape(sub)}</div>
      </div>
    </div>
    <button id="theme-btn" class="theme-btn" title="Alternar modo escuro/claro">☾</button>
  </div>
</header>
<main>
  <div class="filter-bar">
    <div class="f-group grow"><label>Busca geral</label><input id="f-q" placeholder="Título, autor, veículo ou resumo…"></div>
    <div class="f-group"><label>Ano mín.</label><input id="f-ymin" type="number" placeholder="ex: 2015"></div>
    <div class="f-group"><label>Ano máx.</label><input id="f-ymax" type="number" placeholder="ex: 2026"></div>
    <div class="f-group"><label>Citações mín.</label><input id="f-cmin" type="number" placeholder="ex: 10"></div>
    <div class="f-group"><label>Tipo</label><select id="f-tipo"></select></div>
    <button id="btn-reset" class="btn-reset">Limpar</button>
  </div>
  <div id="chips" class="chips"></div>
  <div id="kpis" class="cards"></div>

  <div class="grid-2">
    <section><h2>Publicações por ano <small>clique para filtrar</small></h2><div id="chart-year"></div><div data-ai-slot="publicacoes_por_ano"></div></section>
    <section><h2>Dispersão Citações × Ano <small>passe o mouse</small></h2><div id="chart-scatter"></div><div data-ai-slot="citacoes_vs_ano"></div></section>
  </div>
  <div class="grid-2">
    <section><h2>Top autores <small>clique para filtrar</small></h2><div id="chart-authors"></div><div data-ai-slot="autores_mais_publicados"></div></section>
    <section><h2>Periódicos e eventos <small>clique para filtrar</small></h2><div id="chart-venues"></div><div data-ai-slot="periodicos_e_eventos"></div></section>
  </div>
  <section><h2>Palavras-chave e termos frequentes <small>clique para filtrar</small></h2><div id="chart-kw" class="kw-cloud"></div><div data-ai-slot="nuvem_de_palavras"></div></section>
  <section><h2>Rede interativa de coautoria <small>passe o mouse ou clique em um autor</small></h2><div id="chart-net"></div><div data-ai-slot="rede_de_coautoria"></div></section>
  {world_map_section}
  <section id="extra-ai-section" style="display:none"><h2>Análises adicionais por IA <small>gráficos complementares e avançados</small></h2><div id="extra-ai-list"></div></section>
  <section>
    <h2>Referências <small>clique no cabeçalho para ordenar</small></h2>
    <div style="overflow-x:auto">
      <table>
        <thead><tr>
          <th data-sort="title">Título</th>
          <th data-sort="authors">Autores</th>
          <th data-sort="year">Ano</th>
          <th data-sort="venue">Local</th>
          <th data-sort="citations">Citações</th>
          <th>Citar</th>
        </tr></thead>
        <tbody id="tbl-body"></tbody>
      </table>
    </div>
  </section>
</main>
<footer>Gerado pelo <b>Scholar Viz</b> · Relatório interativo 100% offline (SVG + JS embutidos, sem dependências externas).</footer>
<div id="tooltip"></div>
<script>{js_code}</script>
</body>
</html>
"""
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(doc)
    return output_path
