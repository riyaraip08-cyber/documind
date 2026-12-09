"""Single-file demo UI served at `/`. No external assets, so it works offline."""

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DocuMind demo</title>
<style>
 body{font:16px/1.5 system-ui,sans-serif;max-width:760px;margin:2rem auto;padding:0 1rem;color:#1a1a1a}
 h1{font-size:1.5rem;margin-bottom:.2rem} .sub{color:#555;margin-top:0}
 input[type=text]{width:100%;padding:.6rem;font-size:1rem;box-sizing:border-box;border:1px solid #bbb;border-radius:6px}
 button{padding:.5rem 1rem;font-size:1rem;margin:.5rem .4rem .5rem 0;border:1px solid #333;background:#111;color:#fff;border-radius:6px;cursor:pointer}
 .chip{display:inline-block;margin:.15rem;padding:.2rem .6rem;border:1px solid #ccc;border-radius:99px;cursor:pointer;font-size:.85rem}
 .card{border:1px solid #ddd;border-radius:8px;padding:1rem;margin-top:1rem} .abstain{border-color:#c90;background:#fff8e6}
 .cite{font-size:.85rem;color:#444;border-left:3px solid #ccc;padding-left:.6rem;margin:.5rem 0}
 code{background:#f2f2f2;padding:0 .25rem;border-radius:3px} #docs{font-size:.9rem;color:#444}
</style></head><body>
<h1>DocuMind</h1>
<p class="sub">Hybrid BM25 + vector retrieval over fictional admin documents. Answers cite document, page and section, or refuse.</p>
<div id="docs">Loading documents...</div>
<p><span class="chip">How much is the deductible?</span><span class="chip">How long is the probation period?</span><span class="chip">What is the deadline for the revenue office?</span><span class="chip">What is the capital of France?</span></p>
<input id="q" type="text" placeholder="Ask a question about the documents..." autofocus>
<button id="ask">Ask</button>
<div id="out"></div>
<script>
const $=s=>document.querySelector(s), esc=t=>String(t).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
fetch('/documents').then(r=>r.json()).then(d=>{$('#docs').textContent='Loaded: '+d.map(x=>x.title).join(' | ')});
async function ask(){
  const question=$('#q').value.trim(); if(question.length<3) return;
  $('#out').innerHTML='<div class="card">Thinking...</div>';
  const r=await fetch('/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question})});
  const a=await r.json();
  if(!r.ok){$('#out').innerHTML='<div class="card abstain">Error: '+esc(JSON.stringify(a))+'</div>';return}
  let h='<div class="card'+(a.abstained?' abstain':'')+'"><b>'+esc(a.answer)+'</b>';
  if(a.abstained) h+='<p>Nothing relevant enough was retrieved, so no answer was generated.</p>';
  for(const c of a.citations) h+='<div class="cite">['+c.ref+'] <code>'+esc(c.doc_id)+'</code> p.'+c.page+(c.section?' - '+esc(c.section):'')+'<br>'+esc(c.snippet)+'...</div>';
  $('#out').innerHTML=h+'</div>';
}
$('#ask').onclick=ask; $('#q').addEventListener('keydown',e=>{if(e.key==='Enter')ask()});
document.querySelectorAll('.chip').forEach(c=>c.onclick=()=>{$('#q').value=c.textContent;ask()});
</script></body></html>"""
