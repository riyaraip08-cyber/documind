"""Single-file demo UI served at `/`.

The idea: the documents are a stack of paper sheets. An answer slides the right sheet to the
front and sweeps a highlighter over the exact sentence it used; a refusal gets a red stamp.
Fonts load from Google Fonts but fall back to system fonts, so the page works offline.
"""

PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>DocuMind: ask your paperwork</title>
<meta name="description" content="Ask a question about sample paperwork and see the exact sentence that answers it, or a refusal when the documents don't say.">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect x='3' y='5' width='26' height='22' rx='3' fill='%23fdfdfe' stroke='%2314213d' stroke-width='2'/%3E%3Crect x='7' y='13' width='18' height='6' fill='%23ffd93d'/%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,400..800&family=Source+Serif+4:opsz,wght@8..60,400..600&display=swap" rel="stylesheet">
<style>
:root{
  --desk:#D5DEE8; --paper:#FDFDFE; --paper-back:#E8EEF5; --ink:#14213D; --muted:#46556B;
  --line:#B3C0CF; --marker:#FFD93D; --stamp:#C23B2E;
  --ui:"Bricolage Grotesque",system-ui,-apple-system,"Segoe UI",sans-serif;
  --doc:"Source Serif 4",Georgia,"Times New Roman",serif;
}
*{box-sizing:border-box}
html{background:var(--desk)}
body{margin:0;color:var(--ink);font:400 1rem/1.55 var(--ui);font-optical-sizing:auto;-webkit-font-smoothing:antialiased}
:focus-visible{outline:3px solid var(--ink);outline-offset:3px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}

.wrap{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);gap:clamp(1.5rem,4vw,4.5rem);
  max-width:1280px;margin:0 auto;padding:clamp(1.25rem,4vw,3.5rem);min-height:100vh;align-items:start}

/* ---------- left column ---------- */
h1{font-weight:800;font-size:clamp(2.3rem,4.8vw,4rem);line-height:1;letter-spacing:-.035em;margin:.4rem 0 1.1rem}
.lede{max-width:33rem;color:var(--muted);font-size:1.08rem;margin:0}
form{display:flex;gap:.5rem;margin:1.25rem 0 .6rem;max-width:36rem}
input[type=text]{flex:1;min-width:0;padding:.85rem 1rem;font:inherit;color:var(--ink);background:#fff;border:2px solid var(--ink);border-radius:4px}
input::placeholder{color:#6B788C}
.go{padding:.85rem 1.2rem;font:inherit;font-weight:700;color:#fff;background:var(--ink);border:2px solid var(--ink);border-radius:4px;cursor:pointer}
.go:hover{background:#22345C}
.drop{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem .9rem;max-width:36rem;margin:1.7rem 0 0;padding:1rem 1.1rem;
  border:2px dashed var(--ink);border-radius:6px;background:rgba(253,253,254,.5);transition:background .2s}
.drop.over{background:rgba(255,217,61,.5);border-style:solid}
.drop:focus-within{outline:3px solid var(--ink);outline-offset:3px}
.pick{display:inline-block;padding:.6rem 1rem;font:700 1rem var(--ui);color:var(--ink);background:var(--paper);border:2px solid var(--ink);border-radius:4px;cursor:pointer}
.pick:hover{background:#fff}
.or{color:var(--muted)}
.note{flex-basis:100%;margin:.15rem 0 0;font-size:.85rem;color:var(--muted)}
.upstatus{max-width:36rem;min-height:1.5rem;margin:.5rem 0 0;font-size:.95rem}
.upstatus.err{color:#8F2418;font-weight:600}
.scope{display:flex;align-items:center;gap:.5rem;margin:0 0 1.5rem;color:var(--muted);font-size:.95rem}
.scope input{accent-color:var(--ink);width:1.05rem;height:1.05rem}
.try{margin:0 0 .35rem;color:var(--muted);font-size:.95rem}
.qs{list-style:none;margin:0 0 2rem;padding:0;max-width:36rem}
.qs button{display:block;width:100%;text-align:left;padding:.5rem .15rem;font:500 1rem/1.35 var(--ui);color:var(--ink);
  background:linear-gradient(transparent 12%,var(--marker) 12%,var(--marker) 92%,transparent 92%) no-repeat 0 0/0% 100%;
  border:0;border-bottom:1px solid var(--line);cursor:pointer;transition:background-size .35s ease}
.qs button:hover,.qs button:focus-visible{background-size:100% 100%}

.answer{min-height:9.5rem;max-width:36rem}
.answer .a{font:500 clamp(1.2rem,2vw,1.45rem)/1.4 var(--doc);margin:0 0 .8rem}
.answer .src{margin:.2rem 0;color:var(--muted);font-size:.95rem}
.answer .src strong{color:var(--ink);font-weight:600}
.answer .none{font:500 clamp(1.2rem,2vw,1.45rem)/1.4 var(--doc);margin:0 0 .8rem}
.answer .hint{color:var(--muted)}
.foot{margin-top:2rem;padding-top:1rem;border-top:1px solid var(--line);max-width:36rem;color:var(--muted);font-size:.9rem}
.foot p{margin:0 0 .5rem}
.foot a{color:var(--ink);font-weight:600;text-underline-offset:3px}

/* ---------- the desk ---------- */
.desk{position:relative;padding-top:.4rem}
.tabrow{display:flex;align-items:flex-end;justify-content:space-between;gap:.75rem;margin-right:44px}
.tabs{display:flex;flex-wrap:wrap;gap:3px;padding-left:6px}
.rm{flex:none;margin-bottom:.35rem;padding:.2rem 0;font:500 .9rem var(--ui);color:var(--muted);background:none;border:0;text-decoration:underline;text-underline-offset:3px;cursor:pointer}
.rm:hover{color:var(--ink)}
.rm[hidden]{display:none}
.tab{padding:.45rem .8rem .4rem;font:600 .85rem/1.2 var(--ui);color:var(--muted);background:var(--paper-back);
  border:0;border-radius:6px 6px 0 0;cursor:pointer;margin-bottom:-1px;position:relative}
.tab[aria-selected=true]{background:var(--paper);color:var(--ink);z-index:40}
.tab:hover{color:var(--ink)}
.stack{position:relative;height:min(74vh,660px);min-height:460px;margin:0 44px 36px 0}
.sheet{position:absolute;inset:0;background:var(--paper);border-radius:0 3px 3px 3px;transform-origin:0 0;
  box-shadow:0 1px 0 rgba(20,33,61,.1),0 14px 26px -12px rgba(20,33,61,.45);
  transform:translate(calc(var(--j) * 11px),calc(var(--j) * 8px)) rotate(calc(var(--j) * .7deg * var(--s)));
  transition:transform .65s cubic-bezier(.2,.8,.2,1)}
.sheet:not(.front){background:#F3F6FA}
.sheet:not(.front) .body{visibility:hidden}
.stack.deal .sheet{animation:deal .7s cubic-bezier(.2,.8,.2,1) both;animation-delay:calc(var(--i) * 110ms)}
.sheet.fresh{animation:deal .6s cubic-bezier(.2,.8,.2,1) both}
@keyframes deal{from{translate:0 -46px;opacity:0}to{translate:0 0;opacity:1}}

.body{position:relative;height:100%;overflow:auto;padding:2.1rem clamp(1.25rem,3.2vw,2.6rem) 2.5rem;font:400 1.05rem/1.75 var(--doc);scroll-behavior:smooth}
.body h2{font:700 1.3rem/1.25 var(--ui);letter-spacing:-.01em;margin:0 0 1.1rem}
.body h3{font:600 1rem/1.3 var(--ui);margin:1.6rem 0 .35rem}
.body p{margin:0 0 .9rem;max-width:62ch}
.body .pg{color:var(--muted);font:500 .85rem var(--ui);margin-top:1.2rem}
.s.hit{background:linear-gradient(transparent 14%,var(--marker) 14%,var(--marker) 90%,transparent 90%) no-repeat 0 0/0% 100%;
  -webkit-box-decoration-break:clone;box-decoration-break:clone;transition:background-size .85s cubic-bezier(.3,.7,.2,1)}
.s.hit.on{background-size:100% 100%}

.stamp{position:absolute;left:46%;top:46%;z-index:60;pointer-events:none;color:var(--stamp);border:5px solid var(--stamp);outline:2px solid var(--stamp);outline-offset:-12px;
  border-radius:8px;padding:.55rem 1.3rem;font:800 clamp(1.7rem,4vw,2.7rem)/1 var(--ui);letter-spacing:.01em;white-space:nowrap;
  background:rgba(253,253,254,.45);mix-blend-mode:multiply;transform:translate(-50%,-50%) rotate(-8deg)}
.stamp[hidden]{display:none}
.stamp.drop{animation:drop .34s cubic-bezier(.2,1.5,.4,1) both}
@keyframes drop{from{transform:translate(-50%,-50%) rotate(-8deg) scale(2.2);opacity:0}to{transform:translate(-50%,-50%) rotate(-8deg) scale(1);opacity:.92}}

.loading{padding:3rem 1rem;color:var(--muted)}

@media (max-width:900px){
  .wrap{grid-template-columns:1fr}
  .stack{height:min(68vh,560px)}
}
@media (prefers-reduced-motion:reduce){
  *,*::before,*::after{animation-duration:.01ms!important;animation-delay:0s!important;transition-duration:.01ms!important;scroll-behavior:auto!important}
}
</style>
</head>
<body>
<main class="wrap">
  <section>
    <h1>Ask a question. See the line that answers it.</h1>
    <p class="lede">Upload a document and ask about it. DocuMind answers only from what the pages say, and highlights the sentence it used. When the pages don't say, it refuses.</p>

    <div class="drop" id="drop">
      <input id="file" class="sr" type="file" accept=".pdf,.txt,.md,application/pdf,text/plain,text/markdown">
      <label class="pick" for="file">Choose a PDF, TXT or Markdown file</label>
      <span class="or">or drop it here</span>
      <p class="note">Up to 5 MB and 40 pages. Your file stays in this demo server's memory for about an hour, and only this browser tab can see it. Don't upload anything private.</p>
    </div>
    <p class="upstatus" id="upstatus" role="status"></p>

    <form id="f" autocomplete="off">
      <label class="sr" for="q">Your question</label>
      <input id="q" type="text" maxlength="300" placeholder="Ask a question about your documents...">
      <button class="go" type="submit">Find the answer</button>
    </form>

    <label class="scope"><input type="checkbox" id="only"> Only search the document on top</label>

    <p class="try">No file handy? Try one of these on the sample documents:</p>
    <ul class="qs" id="qs"></ul>

    <div class="answer" id="answer" aria-live="polite">
      <p class="hint">Pick a question or type your own. The matching sentence is highlighted on the page.</p>
    </div>

    <div class="foot">
      <p id="mode"></p>
      <p><a href="https://github.com/riyaraip08-cyber/documind">Source code on GitHub</a> &nbsp; <a href="/docs">API reference</a></p>
    </div>
  </section>

  <section class="desk" aria-label="Documents">
    <div class="tabrow">
      <div class="tabs" id="tabs" role="tablist" aria-label="Documents"></div>
      <button class="rm" id="remove" type="button" hidden>Remove this file</button>
    </div>
    <div class="stack" id="stack">
      <div class="loading" id="loading">Loading the documents. The free server can take up to 30 seconds to wake up.</div>
      <div class="stamp" id="stamp" hidden>No source found</div>
    </div>
  </section>
</main>

<script>
const $ = s => document.querySelector(s);
const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
const norm = t => t.replace(/\s+/g, ' ').trim();
const SENT = /(?<=[.!?])\s+(?=[A-Z0-9(])/;
const sentences = t => norm(t).split(SENT).filter(Boolean);
const friendly = id => { const s = id.replace(/-[0-9a-f]{6}$/, '').replace(/-/g, ' '); return s[0].toUpperCase() + s.slice(1); };
const STOP = new Set('a an and are as at be by for from has have how i in is it its of on or that the their there this to was were what when where which who will with you your do does can may must shall under per if not no any all my me'.split(' '));
const toks = t => (t.toLowerCase().match(/[a-z0-9äöüß€%]+/g) || []).filter(w => !STOP.has(w));

const QUESTIONS = [
  'How many months of rent is the security deposit?',
  'How long is the trial period in my job?',
  'How quickly must I report damage?',
  'What happens if I miss the submission date?',
  'What is the capital of France?'
];

const SID = (() => { try { let s = sessionStorage.getItem('dm-sid'); if (!s) { s = crypto.randomUUID(); sessionStorage.setItem('dm-sid', s); } return s; } catch (e) { return crypto.randomUUID(); } })();
const api = (path, opts = {}) => fetch(path, { ...opts, headers: { ...(opts.headers || {}), 'X-Session': SID } });
let docs = [], order = [];

/* ---------- build the stack ---------- */
function buildSheet(d, i) {
  const el = document.createElement('article');
  el.className = 'sheet'; el.id = 'sheet-' + d.doc_id;
  el.setAttribute('role', 'tabpanel'); el.setAttribute('aria-labelledby', 'tab-' + d.doc_id);
  el.style.setProperty('--s', i % 2 ? 1 : -1); el.style.setProperty('--i', i);
  const body = document.createElement('div'); body.className = 'body'; body.tabIndex = 0;
  d.pages.forEach((page, pi) => {
    page.split(/\n\s*\n/).forEach((para, k) => {
      const lines = para.split('\n').filter(l => l.trim()); if (!lines.length) return;
      const text = norm(lines.join(' '));
      if (pi === 0 && k === 0) { const h = document.createElement('h2'); h.textContent = text; body.append(h); return; }
      if (lines.length === 1 && text.length < 90 && !/[.,;:]$/.test(text)) { const h = document.createElement('h3'); h.textContent = text; body.append(h); return; }
      const p = document.createElement('p');
      sentences(text).forEach(s => { const sp = document.createElement('span'); sp.className = 's'; sp.textContent = s; p.append(sp, ' '); });
      body.append(p);
    });
    if (d.pages.length > 1) { const n = document.createElement('div'); n.className = 'pg'; n.textContent = 'Page ' + (pi + 1) + ' of ' + d.pages.length; body.append(n); }
  });
  el.append(body);
  return el;
}

function applyOrder() {
  order.forEach((id, j) => {
    const sheet = document.getElementById('sheet-' + id), tab = document.getElementById('tab-' + id);
    sheet.style.setProperty('--j', Math.min(j, 4)); sheet.style.zIndex = 40 - j;
    sheet.classList.toggle('front', j === 0);
    if (j === 0) sheet.removeAttribute('inert'); else sheet.setAttribute('inert', '');
    tab.setAttribute('aria-selected', j === 0); tab.tabIndex = j === 0 ? 0 : -1;
  });
  const top = docs.find(d => d.doc_id === order[0]);
  $('#remove').hidden = !top || top.sample;
}
function bringToFront(id) { order = [id, ...order.filter(x => x !== id)]; applyOrder(); }

function buildTab(d) {
  const b = document.createElement('button');
  b.className = 'tab'; b.id = 'tab-' + d.doc_id; b.type = 'button'; b.setAttribute('role', 'tab');
  b.setAttribute('aria-controls', 'sheet-' + d.doc_id); b.textContent = friendly(d.doc_id);
  b.onclick = () => { clearMarks(); $('#stamp').hidden = true; bringToFront(d.doc_id); };
  $('#tabs').append(b);
}
function buildTabs() {
  const tabs = $('#tabs');
  docs.forEach(buildTab);
  tabs.addEventListener('keydown', e => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    const ids = docs.map(d => d.doc_id), cur = ids.indexOf(order[0]);
    const next = ids[(cur + (e.key === 'ArrowRight' ? 1 : ids.length - 1)) % ids.length];
    clearMarks(); bringToFront(next); document.getElementById('tab-' + next).focus();
  });
}

/* ---------- highlighting ---------- */
function clearMarks() { document.querySelectorAll('.s.hit').forEach(s => s.classList.remove('hit', 'on')); }

function targetsFor(cite, answer, question) {
  const cs = sentences(cite.text || cite.snippet || '');
  const ans = norm(answer.replace(/\[\d+\]/g, ''));
  let t = cs.filter(s => ans.includes(s));                 // extractive answers quote the sentence itself
  if (!t.length) {                                         // generated answers: best word overlap with the question
    const q = new Set(toks(question)); let best = null, bs = 0;
    cs.forEach(s => { const sc = toks(s).filter(w => q.has(w)).length; if (sc > bs) { bs = sc; best = s; } });
    if (best) t = [best];
  }
  return new Set(t);
}

function markSheet(docId, targets) {
  const sheet = document.getElementById('sheet-' + docId); if (!sheet) return [];
  const hits = [];
  sheet.querySelectorAll('.s').forEach(s => { if (targets.has(norm(s.textContent))) { s.classList.add('hit'); hits.push(s); } });
  return hits;
}

/* ---------- ask ---------- */
function setAnswer(nodes) { const a = $('#answer'); a.replaceChildren(...nodes); }
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text) e.textContent = text; return e; }

async function ask(question, auto = false, allDocs = false) {
  question = question.trim(); if (question.length < 3) return;
  if (allDocs) $('#only').checked = false;
  const scope = $('#only').checked ? order[0] : null;
  if (!auto && matchMedia('(max-width:900px)').matches)   // single column: bring the sheets into view
    document.querySelector('.desk').scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
  $('#q').value = question;
  clearMarks(); $('#stamp').hidden = true; $('#stamp').classList.remove('drop');
  setAnswer([el('p', 'hint', 'Searching the documents...')]);
  let a;
  try {
    const r = await api('/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question, doc_id: scope }) });
    if (r.status === 404) {
      const p = el('p', 'none', 'That file is no longer on the server.'); p.setAttribute('role', 'alert');
      setAnswer([p, el('p', 'src', 'Demo files expire after about an hour. Upload it again to keep going.')]); return;
    }
    if (!r.ok) throw new Error(r.status);
    a = await r.json();
  } catch (e) {
    const p = el('p', 'none', 'The server did not answer.'); p.setAttribute('role', 'alert');
    setAnswer([p, el('p', 'src', 'It may still be waking up. Wait a few seconds and ask again.')]);
    return;
  }

  if (a.abstained) {
    setAnswer([el('p', 'none', "The documents don't say."),
      el('p', 'src', 'Nothing in the five files was close enough to this question, so DocuMind refused instead of guessing.')]);
    const s = $('#stamp'); s.hidden = false; void s.offsetWidth; s.classList.add('drop');
    return;
  }

  const nodes = [el('p', 'a', a.answer.replace(/\s*\[\d+\]/g, '').trim())];
  if (!a.grounded || !a.citations.length) nodes.push(el('p', 'src', 'No source was cited for this answer, so check it against the documents.'));
  const seen = new Set();
  a.citations.forEach(c => {
    const key = c.doc_id + '|' + c.section + '|' + c.page; if (seen.has(key)) return; seen.add(key);
    const p = el('p', 'src'); p.append('Found in ', el('strong', '', friendly(c.doc_id)));
    p.append((c.section ? ', section ' + c.section : '') + ', page ' + c.page + '.');
    nodes.push(p);
  });
  setAnswer(nodes);

  const first = a.citations[0]; if (!first) return;
  const hitsByDoc = {};
  a.citations.forEach(c => { hitsByDoc[c.doc_id] = (hitsByDoc[c.doc_id] || []).concat(markSheet(c.doc_id, targetsFor(c, a.answer, question))); });
  bringToFront(first.doc_id);
  const hits = hitsByDoc[first.doc_id] || [];
  setTimeout(() => {
    Object.values(hitsByDoc).flat().forEach(h => h.classList.add('on'));
    if (hits[0]) { const body = hits[0].closest('.body'); body.scrollTo({ top: Math.max(0, hits[0].offsetTop - 90), behavior: reduce ? 'auto' : 'smooth' }); }
  }, reduce ? 0 : 500);
}

/* ---------- upload and remove ---------- */
function status(msg, isErr = false) { const u = $('#upstatus'); u.textContent = msg; u.classList.toggle('err', isErr); }

function addDoc(d) {
  const i = docs.findIndex(x => x.doc_id === d.doc_id);
  if (i >= 0) {                                   // same file uploaded again: replace it
    document.getElementById('sheet-' + d.doc_id)?.remove(); document.getElementById('tab-' + d.doc_id)?.remove();
    docs.splice(i, 1); order = order.filter(x => x !== d.doc_id);
  }
  docs.push(d);
  const sheet = buildSheet(d, docs.length - 1);
  sheet.classList.add('fresh'); sheet.addEventListener('animationend', () => sheet.classList.remove('fresh'), { once: true });
  $('#stack').insertBefore(sheet, $('#stamp'));
  buildTab(d);
  clearMarks(); $('#stamp').hidden = true;
  order = [d.doc_id, ...order]; applyOrder();
}

async function upload(file) {
  if (!file) return;
  status('Reading ' + file.name + '...');
  const fd = new FormData(); fd.append('file', file);
  try {
    const r = await api('/documents', { method: 'POST', body: fd });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) { status(typeof j.detail === 'string' ? j.detail : 'The upload failed. Try again.', true); return; }
    const full = await (await api('/documents/' + j.doc_id)).json();
    addDoc({ ...j, ...full });
    $('#only').checked = true;
    status('Added ' + friendly(j.doc_id) + ': ' + j.pages + (j.pages === 1 ? ' page' : ' pages') + ', ' + j.chunks + (j.chunks === 1 ? ' passage' : ' passages') + '. Ask about it below.');
    $('#answer').replaceChildren(el('p', 'hint', 'Your file is on top of the stack. Ask a question about it.'));
    $('#q').value = ''; $('#q').focus();
  } catch (e) {
    status('The server did not answer. It may still be waking up, so try again in a few seconds.', true);
  }
}

function setupUpload() {
  const drop = $('#drop'), input = $('#file');
  input.addEventListener('change', () => { upload(input.files[0]); input.value = ''; });
  ['dragenter', 'dragover'].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove('over'); }));
  drop.addEventListener('drop', e => upload(e.dataTransfer.files[0]));
  $('#remove').addEventListener('click', async () => {
    const id = order[0], d = docs.find(x => x.doc_id === id); if (!d || d.sample) return;
    const r = await api('/documents/' + id, { method: 'DELETE' });
    if (!r.ok && r.status !== 404) { status('Could not remove the file. Try again.', true); return; }
    document.getElementById('sheet-' + id)?.remove(); document.getElementById('tab-' + id)?.remove();
    docs = docs.filter(x => x.doc_id !== id); order = order.filter(x => x !== id);
    clearMarks(); applyOrder();
    if (!docs.some(x => !x.sample)) $('#only').checked = false;
    status('Removed ' + friendly(id) + '.');
    $('#answer').replaceChildren(el('p', 'hint', 'Pick a question or type your own. The matching sentence is highlighted on the page.'));
  });
}

/* ---------- boot ---------- */
async function boot() {
  QUESTIONS.forEach(q => { const li = el('li'); const b = el('button', '', q); b.type = 'button'; b.onclick = () => ask(q, false, true); li.append(b); $('#qs').append(li); });
  $('#f').addEventListener('submit', e => { e.preventDefault(); ask($('#q').value); });

  try {
    const list = await (await api('/documents')).json();
    docs = await Promise.all(list.map(async d => ({ ...d, ...(await (await api('/documents/' + d.doc_id)).json()) })));
  } catch (e) {
    $('#loading').textContent = 'The documents could not be loaded. Reload the page in a few seconds.'; return;
  }
  $('#loading').remove();
  const stack = $('#stack'); stack.classList.add('deal');
  docs.forEach((d, i) => stack.insertBefore(buildSheet(d, i), $('#stamp')));
  buildTabs(); order = docs.map(d => d.doc_id); applyOrder();

  setupUpload();
  fetch('/health').then(r => r.json()).then(h => {
    $('#mode').textContent = h.llm
      ? 'Answers are written by a language model from the retrieved passages, and every citation is checked.'
      : 'This public demo has no language model attached. It quotes the matching sentences from the files instead of writing an answer.';
  }).catch(() => {});

  setTimeout(() => ask(QUESTIONS[1], true, true), reduce ? 0 : 900);   // show the idea without waiting for a click
}
boot();
</script>
</body>
</html>"""
