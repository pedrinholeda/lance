"""Painel web local (stdlib only). `python lance.py serve` e abre o navegador."""

from __future__ import annotations

import json
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from pipeline.util import log

from .dashboard import snapshot
from .db import DB

PAGE = r"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>lance — cortes</title>
<style>
:root{--bg:#0b0c0f;--card:#14161b;--line:#23262e;--fg:#e8eaed;--dim:#8b929e;--acc:#ffd400;--ok:#3ddc84;--bad:#ff5c5c}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 ui-sans-serif,system-ui,Segoe UI,Roboto,sans-serif}
header{position:sticky;top:0;z-index:5;display:flex;align-items:center;gap:16px;padding:14px 20px;background:rgba(11,12,15,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
header h1{margin:0;font-size:15px;font-weight:600;letter-spacing:.02em}
header h1 b{color:var(--acc)}
.pill{font-size:11px;padding:3px 9px;border-radius:99px;border:1px solid var(--line);color:var(--dim)}
.pill.live{color:var(--ok);border-color:rgba(61,220,132,.4)}
main{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:18px;padding:18px 20px 60px;align-items:start}
@media(max-width:1000px){main{grid-template-columns:1fr}}
h2{font-size:11px;text-transform:uppercase;letter-spacing:.12em;color:var(--dim);margin:0 0 10px;font-weight:600}
.streams{display:grid;gap:10px;margin-bottom:22px}
.addlive{display:flex;gap:8px;margin-bottom:10px;flex-wrap:wrap}
.addlive input{flex:1 1 220px;min-width:0;padding:9px 12px;border-radius:9px;border:1px solid var(--line);background:#0f1116;color:var(--fg);font-size:13px}
.addlive input:focus{outline:none;border-color:#3a3f4b}
.addlive button{padding:9px 16px;border-radius:9px;border:1px solid #2f3540;background:#1b1e25;color:var(--fg);font-weight:600;cursor:pointer}
.addlive button:hover{border-color:#4a515f}
.stream .kill{margin-left:auto;background:none;border:1px solid var(--line);color:var(--dim);border-radius:7px;padding:4px 9px;cursor:pointer;font-size:12px}
.stream .kill:hover{border-color:rgba(255,92,92,.5);color:var(--bad)}
.stream .opt{background:none;border:1px solid var(--line);color:var(--dim);border-radius:7px;padding:4px 9px;cursor:pointer;font-size:12px}
.stream .opt:hover{border-color:#4a515f;color:var(--fg)}
.stream .rm{background:none;border:1px solid var(--line);color:#6b7280;border-radius:7px;padding:4px 9px;cursor:pointer;font-size:12px}
.stream .rm:hover{border-color:rgba(255,92,92,.5);color:var(--bad)}
.clip .parts{display:flex;flex-wrap:wrap;gap:4px;margin:4px 0}
.clip .parts span{font-size:10px;padding:2px 6px;border-radius:6px;background:#1b1e25;color:var(--dim)}
.clip .parts .hi{color:var(--ok)}
.clip .parts .lo{color:var(--bad)}
.clip .del{display:block;width:100%;margin-top:6px;padding:6px 0;border-radius:7px;border:1px solid #2f3540;background:none;color:#6b7280;font-size:11px;cursor:pointer}
.clip .del:hover{border-color:rgba(255,92,92,.5);color:var(--bad)}
#opts{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;color:var(--fg);width:min(92vw,380px)}
#opts h3{margin:0 0 4px;font-size:15px}
#opts .sub{color:var(--dim);font-size:12px;margin:0 0 12px;word-break:break-all}
#opts label{display:grid;gap:5px;font-size:12px;color:var(--dim);margin-bottom:10px}
#opts select{padding:8px 10px;border-radius:8px;border:1px solid var(--line);background:#0f1116;color:var(--fg);font-size:13px}
#opts .hint{font-size:11px;color:#6b7280;margin:-4px 0 10px}
#opts .row{display:flex;gap:8px;margin-top:6px}
#opts .row button{position:static;flex:1;padding:8px 0;border-radius:8px;border:1px solid #2f3540;background:#1b1e25;color:var(--fg);font-size:13px;cursor:pointer}
#opts .row button.ok{border-color:rgba(255,212,0,.5);color:var(--acc)}
#opts .err{color:var(--bad);font-size:12px;min-height:16px}
.stream{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px;display:flex;gap:12px;align-items:center}
.pv{width:184px;aspect-ratio:16/9;border-radius:8px;background:#000;object-fit:cover;flex:0 0 auto;display:block}
.sinfo{flex:1 1 auto;min-width:0;display:grid;gap:7px}
.srow{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.stream .dot{width:8px;height:8px;border-radius:99px;background:var(--bad);flex:0 0 auto}
.stream .dot.on{background:var(--ok);box-shadow:0 0 0 4px rgba(61,220,132,.12)}
.stream .name{font-weight:600}
.stream .meta{color:var(--dim);font-size:12px;white-space:nowrap}
.bar{height:4px;background:#1d2027;border-radius:99px;overflow:hidden;flex:1 1 140px;min-width:100px}
.bar i{display:block;height:100%;background:var(--acc);transition:width .4s}
.clips{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:14px}
.clip{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden;transition:border-color .15s}
.clip:hover{border-color:#3a3f4b}
.clip .thumbwrap{position:relative;aspect-ratio:9/16;background:#0f1116;cursor:pointer;overflow:hidden}
.clip img{width:100%;height:100%;object-fit:cover;display:block}
.clip .nocap{position:absolute;inset:0;display:grid;place-items:center;color:#3a3f4b;font-size:11px}
.clip .badges{position:absolute;top:8px;left:8px;right:8px;display:flex;gap:6px;justify-content:space-between}
.badge{font-size:10px;font-weight:700;padding:3px 7px;border-radius:6px;background:rgba(0,0,0,.7);letter-spacing:.04em}
.badge.score{color:var(--acc)}
.badge.layout{color:#9ad1ff}
.badge.size{color:var(--dim);font-weight:500}
.clip .body{padding:10px 12px 12px}
.clip .t{font-weight:600;font-size:13px;line-height:1.35;margin-bottom:4px}
.clip .h{font-size:11px;color:var(--acc);margin-bottom:6px}
.clip .c{font-size:11px;color:var(--dim);max-height:3.2em;overflow:hidden}
.clip .tags{font-size:10px;color:#5c93c4;margin-top:6px;word-break:break-word}
.clip .foot{display:flex;justify-content:space-between;margin-top:8px;font-size:10px;color:#555c69}
.clip .vote{display:flex;gap:6px;margin-top:8px}
.clip .vote button{flex:1;background:#1b1e25;border:1px solid var(--line);color:var(--dim);border-radius:7px;padding:5px 0;cursor:pointer;font-size:13px;transition:.15s}
.clip .vote button:hover{border-color:#3a3f4b;color:var(--fg)}
.clip .vote .up.on{background:rgba(61,220,132,.16);border-color:rgba(61,220,132,.5);color:var(--ok)}
.clip .vote .dn.on{background:rgba(255,92,92,.16);border-color:rgba(255,92,92,.5);color:var(--bad)}
.clip .pub{display:block;width:100%;margin-top:6px;padding:6px 0;border-radius:7px;border:1px solid #2f3540;background:#1b1e25;color:var(--dim);font-size:11px;text-align:center;text-decoration:none;cursor:pointer}
.clip .pub:hover{border-color:#4a515f;color:var(--fg)}
.clip .pub.done{color:var(--ok);border-color:rgba(61,220,132,.4)}
.clip .pub.up{color:var(--acc);border-color:rgba(255,212,0,.4)}
.clip .pub.err{color:var(--bad);border-color:rgba(255,92,92,.4)}
.side{display:grid;gap:18px;position:sticky;top:70px}
.panel{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.panel .ph{padding:10px 12px;border-bottom:1px solid var(--line);font-size:11px;text-transform:uppercase;letter-spacing:.1em;color:var(--dim)}
.log{max-height:340px;overflow:auto;padding:8px 10px;font:11px/1.6 ui-monospace,Consolas,monospace}
.log div{display:flex;gap:8px;white-space:pre-wrap;word-break:break-word}
.log time{color:#4d5460;flex:0 0 auto}
.log .err{color:var(--bad)}
.log .warn{color:var(--acc)}
.log .score{color:var(--ok)}
.empty{padding:24px;text-align:center;color:#4d5460;font-size:12px}
.clip .edit{display:grid;gap:7px;margin-top:8px;padding:9px;border:1px solid var(--line);border-radius:9px;background:#0f1116}
.clip .edit label{display:grid;gap:4px;font-size:11px;color:var(--dim)}
.clip .edit textarea{width:100%;box-sizing:border-box;padding:6px 8px;border-radius:7px;border:1px solid var(--line);background:#14171d;color:var(--fg);font:12px inherit;resize:vertical}
.clip .edit select{padding:6px 8px;border-radius:7px;border:1px solid var(--line);background:#14171d;color:var(--fg);font-size:12px}
.clip .edit input[type=text]{width:100%;box-sizing:border-box;padding:7px 9px;border-radius:7px;border:1px solid var(--line);background:#14171d;color:var(--fg);font-size:12px}
.clip .edit .sw{display:flex;align-items:center;gap:6px;font-size:11px;color:var(--dim)}
.clip .edit .row{display:flex;gap:6px}
.clip .edit .row button{flex:1;padding:6px 0;border-radius:7px;border:1px solid #2f3540;background:#1b1e25;color:var(--fg);font-size:11px;cursor:pointer}
.clip .edit .row button.ok{border-color:rgba(255,212,0,.5);color:var(--acc)}
.clip .edit .row button:disabled{opacity:.5;cursor:wait}
.clip .edit .msg{font-size:11px;color:var(--dim);min-height:14px}
.clip .edit .msg.err{color:var(--bad)}
dialog{border:none;background:transparent;padding:0;max-width:min(92vw,420px)}
dialog::backdrop{background:rgba(0,0,0,.8)}
dialog video{width:100%;border-radius:12px;display:block}
dialog button{position:absolute;top:-34px;right:0;background:none;border:none;color:#fff;font-size:22px;cursor:pointer}
</style></head>
<body>
<header>
  <h1>lance <b>·</b> cortes</h1>
  <span class="pill" id="live-pill">—</span>
  <span class="pill" id="clip-pill">—</span>
  <span class="pill" id="cost-pill">—</span>
  <span class="pill" id="fb-pill">—</span>
  <span class="pill" id="clock">—</span>
</header>
<main>
  <div>
    <h2>lives</h2>
    <form class="addlive" id="addform">
      <input id="newurl" placeholder="https://www.twitch.tv/canal" required>
      <input id="newtitle" placeholder="título (opcional)">
      <button type="submit">adicionar</button>
    </form>
    <div class="streams" id="streams"></div>
    <h2>clipes</h2>
    <div class="clips" id="clips"></div>
  </div>
  <div class="side">
    <div class="panel"><div class="ph">candidatos</div><div class="log" id="cands"></div></div>
    <div class="panel"><div class="ph">eventos</div><div class="log" id="logs"></div></div>
  </div>
</main>
<dialog id="player"><button onclick="closePlayer()">×</button><video id="v" controls playsinline></video></dialog>
<dialog id="opts"><form method="dialog" id="optsform">
  <h3 id="opts-title">nova live</h3><p class="sub" id="opts-sub"></p>
  <label>a live fala em<select id="opt-spoken"></select></label>
  <label>legenda em<select id="opt-caption"></select></label>
  <p class="hint">idioma diferente da live: a legenda sai traduzida. Fala de outro idioma no meio (o jogo em inglês) também é traduzida ou tirada.</p>
  <label>duração do clipe<select id="opt-len"></select></label>
  <label>sobre o canal (opcional)<input id="opt-note" maxlength="200" placeholder="ex.: reage gritando, foco em clutch" style="padding:8px 10px;border-radius:8px;border:1px solid var(--line);background:#0f1116;color:var(--fg);font-size:13px"></label>
  <p class="hint">o jogo vem sozinho da Twitch; aqui vai o que o juiz deve saber do canal.</p>
  <label>estilo do vídeo e da legenda<select id="opt-tpl"></select></label>
  <p class="hint">os estilos são os templates de Configurações.</p>
  <div class="err" id="opts-err"></div>
  <div class="row"><button type="button" class="ok" id="opts-ok">salvar</button><button type="button" id="opts-cancel">cancelar</button></div>
</form></dialog>
<script>
let lastJson='';
const cards=new Map();
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}

function buildCard(){
  const root=document.createElement('div');root.className='stream';
  const vid=document.createElement('video');
  vid.className='pv';vid.muted=true;vid.autoplay=true;vid.playsInline=true;vid.loop=true;
  const info=document.createElement('div');info.className='sinfo';
  const row1=document.createElement('div');row1.className='srow';
  const dot=document.createElement('span');dot.className='dot';
  const name=document.createElement('span');name.className='name';
  const meta=document.createElement('span');meta.className='meta';
  row1.append(dot,name,meta);
  const row2=document.createElement('div');row2.className='srow';
  const bar=document.createElement('span');bar.className='bar';
  const fill=document.createElement('i');bar.append(fill);
  const mBuf=document.createElement('span');mBuf.className='meta';
  const mFace=document.createElement('span');mFace.className='meta';
  const mClips=document.createElement('span');mClips.className='meta';
  const opt=document.createElement('button');opt.className='opt';opt.textContent='opções';
  const kill=document.createElement('button');kill.className='kill';kill.textContent='parar';
  const rm=document.createElement('button');rm.className='rm';rm.textContent='remover';rm.title='tira da lista; os clipes ficam';
  row2.append(bar,mBuf,mFace,mClips,opt,kill,rm);
  info.append(row1,row2);root.append(vid,info);
  return {root,vid,dot,name,meta,fill,mBuf,mFace,mClips,opt,kill,rm,previewAt:null};
}

function renderStreams(list){
  const host=document.getElementById('streams');
  if(!list.length){host.innerHTML='<div class="empty">nenhuma live cadastrada</div>';cards.clear();return}
  const seen=new Set();
  for(const s of list){
    seen.add(s.slug);
    let c=cards.get(s.slug);
    if(!c){c=buildCard();cards.set(s.slug,c);host.appendChild(c.root)}
    c.dot.className='dot'+(s.live?' on':'');
    c.name.textContent=s.slug;
    c.meta.textContent=s.platform+' · '+(s.title||'—')+' · '+langLabel(s);
    c.opt.onclick=()=>openOpts({slug:s.slug, spoken_lang:s.spoken_lang, caption_lang:s.caption_lang, template:s.template, clip_length:s.clip_length, note:s.note});
    c.fill.style.width=s.buffer_pct+'%';
    c.mBuf.textContent=s.buffer_s+'s buffer';
    c.mFace.textContent=s.facecam?('facecam '+(s.facecam.w|0)+'px'):'sem facecam';
    c.mClips.textContent=s.clips+' clipes';
    c.kill.onclick=()=>stopStream(s.slug);
    c.rm.onclick=()=>removeStream(s.slug);
    c.kill.style.display = s.status==='active' ? 'block' : 'none';
    if(s.preview_at && c.previewAt!==s.preview_at){
      c.previewAt=s.preview_at;
      c.vid.src=s.preview_url+'?t='+s.preview_at;
      const p=c.vid.play();if(p&&p.catch)p.catch(()=>{});
    }
  }
  for(const [slug,c] of cards){if(!seen.has(slug)){c.root.remove();cards.delete(slug)}}
}

function render(d){
  window.CAN_PUBLISH = !!(d.publish && d.publish.ready);
  window.OPTS = d.options;
  const ap=d.auto_publish||{};
  if(ap.enabled){
    document.getElementById('clip-pill').title = 'publica sozinho a partir de nota '+ap.min_score+' ('+ap.privacy+')';
    document.getElementById('clip-pill').textContent += ' · auto ≥'+ap.min_score;
  }
  const live=d.streams.filter(s=>s.live).length;
  document.getElementById('live-pill').textContent=live+'/'+d.streams.length+' no ar';
  document.getElementById('live-pill').className='pill'+(live?' live':'');
  document.getElementById('clip-pill').textContent=d.totals.clips+' clipes'+(d.published_today?(' · '+d.published_today+' no YT hoje'):'');
  const fb=d.feedback||{};
  document.getElementById('fb-pill').textContent = fb.rated
    ? ('precisão '+Math.round(fb.precision*100)+'% · '+fb.good+'👍 '+fb.bad+'👎')
    : 'sem avaliação';
  document.getElementById('fb-pill').className='pill'+(fb.rated && fb.precision>=0.7?' live':'');
  const cal=d.calibration||{};
  document.getElementById('fb-pill').title = cal.why
    ? 'nota mínima '+cal.current+': '+cal.why+(cal.min_score?' (python lance.py calibrar --aplicar)':'')
    : '';
  if(cal.min_score) document.getElementById('fb-pill').textContent += ' · sugere nota '+cal.min_score;
  const c=d.cost||{};
  const hoje=c.hoje||{};
  const cp=document.getElementById('cost-pill');
  cp.textContent='US$ '+(hoje.usd||0).toFixed(2)+' · R$ '+(hoje.brl||0).toFixed(2)+' hoje';
  cp.title='total: US$ '+(c.total&&c.total.usd||0).toFixed(2)
    +' | ASR US$ '+(hoje.by_kind&&hoje.by_kind.asr||0).toFixed(2)
    +' | LLM US$ '+(hoje.by_kind&&hoje.by_kind.llm||0).toFixed(2)
    +' | '+(hoje.calls||0)+' chamadas'
    +' | US$ '+(hoje.per_clip_usd||0).toFixed(3)+' por clipe';
  document.getElementById('clock').textContent=new Date().toLocaleTimeString('pt-BR');

  renderStreams(d.streams);

  window.LAST_CLIPS=d.clips;
  // editor aberto: nao redesenha a grade, senao o que esta sendo digitado some
  if(!window.EDITING) drawClips(d.clips);

  document.getElementById('cands').innerHTML = d.candidates.length? d.candidates.map(c=>{
    const m=c.msg||''; const sc=(m.match(/score=([\d.]+)/)||[])[1];
    const keep=/keep=True/.test(m);
    return '<div><time>'+c.time+'</time><span class="'+(keep?'score':'')+'">'+esc(c.slug)+' '+esc(m.replace('candidato ',''))+'</span></div>';
  }).join('') : '<div class="empty">—</div>';

  document.getElementById('logs').innerHTML = d.logs.length? d.logs.map(l=>{
    const cls=l.level==='error'?'err':(l.level==='warn'?'warn':'');
    return '<div><time>'+l.time+'</time><span class="'+cls+'">'+esc(l.slug||'')+' '+esc(l.msg)+'</span></div>';
  }).join('') : '<div class="empty">—</div>';
}
// nota por parte: mostra onde o clipe e forte e onde e fraco
function partsLine(p){
  const names=[['gancho','gancho'],['momento','momento'],['visual','visual'],['energia','energia'],['ritmo','ritmo']];
  const items=names.filter(([k])=>p&&p[k]!=null).map(([k,l])=>'<span class="'+(p[k]>=7?'hi':(p[k]<5?'lo':''))+'">'+l+' '+p[k]+'</span>');
  return items.length? '<div class="parts">'+items.join('')+'</div>' : '';
}
function drawClips(clips){
  document.getElementById('clips').innerHTML = clips.length? clips.map(c=>{
    const thumb=c.has_thumb? '<img loading="lazy" src="'+c.thumb_url+'" alt="">':'<div class="nocap">sem preview</div>';
    const click=c.video_url? 'onclick="play(\''+c.video_url+'\')"':'';
    return '<div class="clip"><div class="thumbwrap" '+click+'>'+thumb+
      '<div class="badges"><span class="badge score">'+c.score+'</span>'+
      '<span class="badge layout">'+esc(c.layout)+'</span>'+
      '<span class="badge size">'+c.size_mb+'MB</span></div></div>'+
      '<div class="body"><div class="t">'+esc(c.title||'—')+'</div>'+
      '<div class="h">'+esc(c.hook||'')+'</div>'+
      partsLine(c.parts)+
      '<div class="c">'+esc(c.caption||'')+'</div>'+
      '<div class="tags">'+esc(c.hashtags||'')+'</div>'+
      '<div class="foot"><span>'+esc(c.when)+'</span><span>#'+c.id+'</span></div>'+
      '<div class="vote">'+
        '<button class="up'+(c.feedback===1?' on':'')+'" onclick="vote('+c.id+',1)" title="publicaria">👍</button>'+
        '<button class="dn'+(c.feedback===-1?' on':'')+'" onclick="vote('+c.id+',-1)" title="nao presta">👎</button>'+
      '</div>'+publishControl(c)+
      (c.editable && !(c.published&&c.published.state==='done')?
        (window.EDITING&&window.EDITING===c.id? editForm(c) : '<button class="pub" onclick="editClip('+c.id+')">editar frases</button>'):'')+
      (!(c.published&&c.published.state==='uploading')? '<button class="del" onclick="deleteClip('+c.id+')">apagar clipe</button>':'')+
      '</div></div>';
  }).join('') : '<div class="empty">nenhum clipe ainda. o sistema espera o buffer encher e um pico de energia.</div>';
}
async function tick(){
  try{
    const r=await fetch('/api/state',{cache:'no-store'});
    const t=await r.text();
    if(t!==lastJson){lastJson=t;render(JSON.parse(t));}
    document.getElementById('clock').textContent=new Date().toLocaleTimeString('pt-BR');
  }catch(e){document.getElementById('live-pill').textContent='servidor fora';}
}
async function vote(id, v){
  try{
    const r = await fetch('/api/clip/'+id+'/feedback',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({vote:v})});
    if(!r.ok) return;
    lastJson='';
    tick();
  }catch(e){}
}
function publishControl(c){
  const p = c.published || {};
  if(p.state==='done') return '<a class="pub done" href="'+esc(p.url||'#')+'" target="_blank" rel="noopener">no YouTube ✓</a>';
  if(p.state==='uploading'){ const pct = p.progress? Math.round(p.progress*100):0; return '<span class="pub up">enviando '+pct+'%</span>'; }
  if(p.state==='error') return '<button class="pub err" onclick="publishClip('+c.id+')" title="'+esc(p.error||'')+'">reenviar</button>';
  if(!window.CAN_PUBLISH) return '';
  return '<button class="pub" onclick="publishClip('+c.id+')">publicar no YouTube</button>';
}
function editForm(c){
  const hook=c.hook||'', cta=c.cta||'';
  return '<div class="edit">'+
    '<label>gancho (no topo, nos primeiros segundos)<input type="text" id="ed-hook" maxlength="120" value="'+esc(hook)+'"></label>'+
    '<label class="sw"><input type="checkbox" id="ed-sh"'+(c.show_hook!==false?' checked':'')+'> mostrar gancho</label>'+
    '<label>chamada (ex.: SEGUE AÍ, embaixo e no fim)<input type="text" id="ed-cta" maxlength="120" value="'+esc(cta)+'"></label>'+
    '<label class="sw"><input type="checkbox" id="ed-sc"'+(c.show_cta!==false?' checked':'')+'> mostrar chamada</label>'+
    '<label>onde fica a chamada<select id="ed-pos">'+[['auto','automático'],['top','em cima'],['middle','no meio'],['bottom','embaixo']].map(([v,l])=>'<option value="'+v+'"'+((c.cta_position||'auto')===v?' selected':'')+'>'+l+'</option>').join('')+'</select></label>'+
    '<label>frase do final (vazio = a mesma da chamada)<input type="text" id="ed-end" maxlength="120" value="'+esc(c.end_text||'')+'"></label>'+
    '<label class="sw"><input type="checkbox" id="ed-se"'+(c.show_end!==false?' checked':'')+'> mostrar frase do final</label>'+
    '<label>corrigir legenda (uma por linha: errada = certa)<textarea id="ed-fix" rows="2" placeholder="luca = lucia"></textarea></label>'+
    '<div class="row"><button class="ok" id="ed-save" onclick="saveEdit('+c.id+')">salvar e refazer</button>'+
    '<button onclick="cancelEdit()">cancelar</button></div>'+
    '<div class="msg" id="ed-msg"></div></div>';
}
function editClip(id){
  window.EDITING=id;
  drawClips(window.LAST_CLIPS||[]);
  const el=document.getElementById('ed-hook'); if(el) el.focus();
}
function cancelEdit(){
  window.EDITING=null;
  drawClips(window.LAST_CLIPS||[]);
}
async function saveEdit(id){
  const v=k=>document.getElementById(k);
  const body={hook:v('ed-hook').value.trim(), show_hook:v('ed-sh').checked,
              cta:v('ed-cta').value.trim(), show_cta:v('ed-sc').checked,
              cta_position:v('ed-pos').value, end_text:v('ed-end').value.trim(), show_end:v('ed-se').checked,
              fixes:v('ed-fix').value.split('\n').map(l=>l.split('=')).filter(p=>p.length===2&&p[0].trim()&&p[1].trim()).map(p=>[p[0].trim(),p[1].trim()])};
  const msg=v('ed-msg'), btn=v('ed-save');
  btn.disabled=true; msg.className='msg'; msg.textContent='refazendo o vídeo…';
  try{
    const r=await fetch('/api/clip/'+id+'/edit',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const j=await r.json().catch(()=>({}));
    if(!j.ok){ msg.className='msg err'; msg.textContent=j.error||'falhou'; btn.disabled=false; return; }
  }catch(e){ msg.className='msg err'; msg.textContent='servidor fora'; btn.disabled=false; return; }
  window.EDITING=null; lastJson=''; tick();
}
async function removeStream(slug){
  if(!confirm('Remover '+slug+' da lista? Para de acompanhar a live; os clipes dela ficam.')) return;
  await fetch('/api/streams/'+encodeURIComponent(slug)+'/remove',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
  lastJson='';tick();
}
async function deleteClip(id){
  const c=(window.LAST_CLIPS||[]).find(x=>x.id===id)||{};
  if(!confirm('Apagar o clipe #'+id+(c.title?' ("'+c.title+'")':'')+'? O vídeo e os arquivos dele somem do computador. Não dá para desfazer.')) return;
  const r=await fetch('/api/clip/'+id+'/delete',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
  const j=await r.json().catch(()=>({}));
  if(!j.ok){ alert(j.error||'falhou'); return; }
  lastJson='';tick();
}
async function publishClip(id){
  const r = await fetch('/api/clip/'+id+'/publish',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
  const j = await r.json().catch(()=>({}));
  if(j.error) alert(j.error);
  lastJson=''; tick();
}
async function stopStream(slug){
  if(!confirm('parar '+slug+'?')) return;
  await fetch('/api/streams/'+encodeURIComponent(slug)+'/stop',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
  lastJson='';tick();
}
// antes de comecar a analisar: em que idioma a live fala, em qual sai a legenda, que estilo
function langLabel(s){
  const o=window.OPTS||{}, def=o.default_lang||'pt';
  const sp=s.spoken_lang||def, cap=s.caption_lang||sp;
  return (sp===cap? 'legenda '+cap : sp+' → legenda '+cap)+(s.clip_length? ' · '+s.clip_length:'')+(s.template&&s.template!=='default'? ' · '+s.template:'');
}
function fillSelect(el, items, value){
  el.innerHTML=items.map(([v,l])=>'<option value="'+esc(v)+'"'+(v===(value||'')?' selected':'')+'>'+esc(l)+'</option>').join('');
}
function openOpts(st){
  const o=window.OPTS||{langs:{pt:'português'},default_lang:'pt',templates:['default']};
  const langs=Object.entries(o.langs);
  document.getElementById('opts-title').textContent= st.slug? 'opções de '+st.slug : 'nova live';
  document.getElementById('opts-sub').textContent= st.slug? '' : st.url;
  fillSelect(document.getElementById('opt-spoken'), langs, st.spoken_lang||o.default_lang);
  fillSelect(document.getElementById('opt-caption'), [['','igual à live']].concat(langs), st.caption_lang||'');
  fillSelect(document.getElementById('opt-tpl'), o.templates.map(t=>[t,t]), st.template||'default');
  fillSelect(document.getElementById('opt-len'), Object.entries(o.lengths||{padrao:'padrão'}), st.clip_length||'padrao');
  document.getElementById('opt-note').value = st.note||'';
  document.getElementById('opts-err').textContent='';
  window.OPTS_FOR=st;
  document.getElementById('opts').showModal();
}
document.getElementById('opts-cancel').onclick=()=>document.getElementById('opts').close();
document.getElementById('opts-ok').onclick=async()=>{
  const st=window.OPTS_FOR||{}, err=document.getElementById('opts-err');
  const opts={spoken_lang:document.getElementById('opt-spoken').value,
              caption_lang:document.getElementById('opt-caption').value,
              template:document.getElementById('opt-tpl').value,
              clip_length:document.getElementById('opt-len').value,
              note:document.getElementById('opt-note').value.trim()};
  const url= st.slug? '/api/streams/'+encodeURIComponent(st.slug)+'/options' : '/api/streams';
  const body= st.slug? opts : Object.assign({url:st.url, title:st.title}, opts);
  const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const j=await r.json().catch(()=>({}));
  if(!j.ok){ err.textContent=j.error||('erro '+r.status); return; }
  document.getElementById('opts').close();
  if(!st.slug){ document.getElementById('newurl').value=''; document.getElementById('newtitle').value=''; }
  lastJson=''; tick();
};
document.getElementById('addform').addEventListener('submit', (e)=>{
  e.preventDefault();
  openOpts({url:document.getElementById('newurl').value.trim(), title:document.getElementById('newtitle').value.trim()});
});
function play(url){document.getElementById('v').src=url;document.getElementById('player').showModal()}
function closePlayer(){const v=document.getElementById('v');v.pause();v.src='';document.getElementById('player').close()}
tick();setInterval(tick,3000);
</script></body></html>"""


# tempo real (SSE): quantas conexoes, quanto vive cada uma, de quanto em quanto olha
SSE_MAX = 20
SSE_LIFETIME_S = 1800.0
SSE_POLL_S = 1.0
_sse_lock = threading.Lock()
_sse_open = [0]

# painel novo (web/): build do Vite servido em /app
WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
APP_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".json": "application/json; charset=utf-8",
}
APP_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; "
    "media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; "
    "form-action 'self'"
)
APP_NOT_BUILT = """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<title>lance</title><body style="font:14px system-ui;background:#09090b;color:#fafafa;padding:40px">
<h1 style="font-size:20px">Painel novo ainda nao compilado</h1>
<p>Rode uma vez: <code>cd web &amp;&amp; npm ci &amp;&amp; npm run build</code></p>
<p><a href="/" style="color:#FFD400">Voltar ao painel atual</a></p></body></html>"""

LOGIN_PAGE = r"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>lance — entrar</title>
<style>
:root{--bg:#0b0c0f;--card:#14161b;--line:#23262e;--fg:#e8eaed;--dim:#8b929e;--acc:#ffd400;--bad:#ff5c5c}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--fg);
font:14px/1.5 ui-sans-serif,system-ui,Segoe UI,Roboto,sans-serif}
form{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:28px;width:min(92vw,340px)}
h1{margin:0 0 4px;font-size:16px;font-weight:600}
h1 b{color:var(--acc)}
p{margin:0 0 18px;color:var(--dim);font-size:12px}
input{width:100%;padding:11px 13px;border-radius:9px;border:1px solid var(--line);background:#0f1116;color:var(--fg);font-size:14px}
input:focus{outline:none;border-color:#3a3f4b}
button{margin-top:12px;width:100%;padding:11px;border-radius:9px;border:1px solid #2f3540;background:#1b1e25;color:var(--fg);font-weight:600;cursor:pointer}
button:hover{border-color:#4a515f}
.err{margin-top:12px;color:var(--bad);font-size:12px}
</style></head><body>
<form method="post" action="/login">
  <h1>lance <b>·</b> cortes</h1>
  <p>painel privado</p>
  <input type="password" name="password" placeholder="senha" autofocus autocomplete="current-password">
  <button type="submit">entrar</button>
  {erro}
</form></body></html>"""


def _deep_merge(base: dict, override: dict) -> dict:
    import copy

    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


LIMITS: dict[str, tuple[float, float]] = {
    "live.window_s": (30, 180),
    "live.cycle_s": (5, 60),
    "live.buffer_seconds": (120, 1800),
    "live.min_buffer_s": (20, 300),
    "live.max_catchup_s": (30, 600),
    "moments.peak_z": (0.3, 4.0),
    "moments.min_sep_s": (5, 300),
    "moments.context_pre_s": (2, 60),
    "moments.context_post_s": (5, 90),
    "moments.min_clip_s": (5, 60),
    "moments.max_clip_s": (10, 90),
    "classify.min_score": (0, 10),
    "classify.frames": (1, 10),
    "render.fps": (15, 60),
    "render.crf": (14, 32),
    "render.karaoke_size": (40, 140),
    "render.karaoke_words": (1, 6),
    "render.karaoke_margin_v": (40, 700),
    "render.hook_size": (40, 160),
    "render.blur_sigma": (0, 60),
    "render.pip_scale": (0.15, 0.6),
    "render.pip_offset_y": (0, 1200),
    "render.stack_split": (0.25, 0.6),
    "render.stack_border": (0, 20),
    "branding.logo_width": (60, 600),
    "publish.auto_min_score": (0, 10),
    "maintenance.clip_retention_days": (1, 3650),
    "maintenance.keep_unpublished_days": (0, 3650),
    "maintenance.db_retention_days": (7, 3650),
    "maintenance.run_every_hours": (1, 168),
    "classify.jev.min_score": (0, 10),
    "classify.jev.min_event": (0, 1),
    "render.hook_s": (1, 15),
    "branding.end_card_s": (0, 5),
    "branding.handle_offset": (0, 800),
    "branding.cta_offset": (0, 800),
    "publish.max_attempts": (1, 20),
    "publish.retry_minutes": (1, 240),
    "pricing.daily_alert_usd": (0, 1000),
    "render.hook_margin_v": (20, 1700),
    "branding.cta_size": (24, 120),
    "branding.handle_size": (24, 120),
    "branding.watermark_opacity": (0.1, 0.8),
    "pricing.daily_budget_usd": (0, 1000),
    "pricing.max_candidates_per_hour": (0, 10000),
    "pricing.brl_per_usd": (0.1, 100),
}


def _sanitize_config(data: dict) -> dict:
    """Evita config que quebra o pipeline (numero fora de faixa, enum invalido)."""
    for path, (lo, hi) in LIMITS.items():
        keys = path.split(".")
        node = data
        for key in keys[:-1]:
            node = node.get(key) if isinstance(node, dict) else None
            if not isinstance(node, dict):
                break
        if isinstance(node, dict) and keys[-1] in node:
            try:
                value = float(node[keys[-1]])
                node[keys[-1]] = int(value) if float(value).is_integer() and lo >= 1 else value
                node[keys[-1]] = max(lo, min(hi, node[keys[-1]]))
            except (TypeError, ValueError):
                node[keys[-1]] = lo

    enums = {
        ("render", "mode"): {"pad_blur", "crop"},
        ("render", "pip_position"): {"tl", "tr", "bl", "br"},
        ("render", "cam_layout"): {"stack", "pip"},
        ("branding", "logo_position"): {"tl", "tr", "bl", "br"},
        ("publish", "privacy"): {"public", "unlisted", "private"},
        ("classify", "mode"): {"cascade", "llm", "jev"},
        ("render", "preset"): {"ultrafast", "superfast", "veryfast", "faster", "fast", "medium"},
        ("branding", "cta_position"): {"auto", "top", "middle", "bottom"},
        ("render", "hook_position"): {"top", "middle", "bottom"},
        ("render", "karaoke_style"): {"contorno", "caixa"},
        ("render", "audio_censor"): {"bipe", "mudo", "off"},
        ("branding", "handle_style"): {"faixa", "marca"},
        ("branding", "watermark_position"): {"centro", "baixo", "canto"},
        ("render", "font"): {"Arial Black", "Anton", "Archivo Black", "Bebas Neue", "Bangers"},
    }
    for (section, key), allowed in enums.items():
        node = data.get(section)
        if isinstance(node, dict) and key in node and node[key] not in allowed:
            node[key] = sorted(allowed)[0]
    return data


# Mudar estes caminhos pelo painel deixaria quem chega no painel desviar a chave de API
# (endpoint de LLM/ASR com key_env) ou apontar a limpeza de orfaos para qualquer pasta.
# Ficam so no config.json, editado a mao.
# maior corpo aceito num POST (a foto de perfil vai em base64, ate 3 MB)
MAX_BODY = 8 * 1024 * 1024

PROTECTED_CONFIG = ("llm", "asr.base_urls", "work_dir", "out_dir")

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_MISSING = object()


def _dig(data: Any, keys: list[str]) -> Any:
    node = data
    for key in keys:
        if not isinstance(node, dict) or key not in node:
            return _MISSING
        node = node[key]
    return node


def protected_changes(current: dict, payload: dict) -> list[str]:
    """Caminhos protegidos que o payload tenta mudar (mandar igual ao atual e ok)."""
    changed = []
    for path in PROTECTED_CONFIG:
        keys = path.split(".")
        wanted = _dig(payload, keys)
        if wanted is not _MISSING and wanted != _dig(current, keys):
            changed.append(path)
    return changed


def host_name(value: str | None) -> str:
    """'Localhost:8787' -> 'localhost'; '[::1]:8787' -> '::1'."""
    raw = (value or "").strip().lower()
    if raw.startswith("["):
        return raw[1:].split("]", 1)[0]
    if raw.count(":") == 1:
        return raw.split(":", 1)[0]
    return raw


def extra_hosts() -> set[str]:
    """Nomes liberados alem do loopback: LANCE_PANEL_HOSTS=painel.exemplo.com,192.168.0.10"""
    import os

    raw = os.environ.get("LANCE_PANEL_HOSTS") or ""
    return {host_name(h) for h in raw.split(",") if h.strip()}


def host_allowed(host_header: str | None, auth_enabled: bool) -> bool:
    """Barra DNS rebinding: um site que aponta o proprio dominio para 127.0.0.1.

    Sem senha o painel so responde a nomes de loopback (ou aos liberados). Com senha, o
    cookie de sessao nao vai para o dominio do atacante, entao qualquer nome serve, a menos
    que LANCE_PANEL_HOSTS esteja definido: ai vale a lista.
    """
    name = host_name(host_header)
    extra = extra_hosts()
    if name in LOOPBACK_HOSTS or name in extra:
        return True
    return auth_enabled and not extra


def same_origin(origin: str | None, referer: str | None, host_header: str | None) -> bool:
    """Para metodo que muda estado: Origin (ou Referer) tem que ser o proprio painel.

    Sem nenhum dos dois e cliente fora do navegador (curl, script): passa, porque CSRF so
    acontece dentro de um navegador, e todo navegador atual manda Origin em POST.
    """
    from urllib.parse import urlsplit

    host = (host_header or "").strip().lower()
    for value in (origin, referer):
        if value is None:
            continue
        if value.strip().lower() == "null":
            return False
        return urlsplit(value.strip()).netloc.lower() == host
    return True


def _cookie(token: str, secure: bool, max_age: int) -> str:
    parts = [
        f"lance_session={token}",
        "Path=/",
        "HttpOnly",
        "SameSite=Strict",
        f"Max-Age={max_age}",
    ]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


def _handler(cfg: Any, db: DB, auth: Any = None, cookie_secure: bool = False):
    out_dir = cfg.out_dir.resolve()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args: Any) -> None:  # silencia o log de cada request
            return

        # -- helpers de sessao ------------------------------------------
        def _token(self) -> str | None:
            raw = self.headers.get("Cookie") or ""
            for part in raw.split(";"):
                name, _, value = part.strip().partition("=")
                if name == "lance_session":
                    return value
            return None

        def _authed(self) -> bool:
            if auth is None or not auth.enabled:
                return True  # sem senha configurada: so roda em localhost
            return auth.validate(self._token())

        def _security_headers(self, csp: str = "frame-ancestors 'none'") -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", csp)
            self.send_header("Referrer-Policy", "same-origin")

        def _guard(self, path: str) -> bool:
            """Host, Origin e tipo do corpo. Devolve False se ja respondeu com erro."""
            auth_on = bool(auth is not None and auth.enabled)
            if not host_allowed(self.headers.get("Host"), auth_on):
                self._send(403, b"host nao permitido", "text/plain; charset=utf-8")
                return False
            if self.command not in UNSAFE_METHODS:
                return True
            if not same_origin(
                self.headers.get("Origin"), self.headers.get("Referer"), self.headers.get("Host")
            ):
                self._send(403, b"origem nao permitida", "text/plain; charset=utf-8")
                return False
            # application/json obriga o navegador a perguntar antes (preflight CORS), e o
            # painel nunca libera outra origem: um site de fora nao consegue nem enviar.
            ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if path.startswith("/api/") and ctype != "application/json":
                self._send(415, b"use Content-Type: application/json", "text/plain; charset=utf-8")
                return False
            return True

        def _redirect(self, location: str, cookie: str | None = None) -> None:
            self.send_response(302)
            self.send_header("Location", location)
            self.send_header("Content-Length", "0")
            self._security_headers()
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()

        def _send(self, code: int, body: bytes, ctype: str, cache: bool = False) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store" if not cache else "public, max-age=3600")
            self._security_headers()
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            path = unquote(self.path.split("?")[0])
            if not self._guard(path):
                return

            if path == "/login":
                body = LOGIN_PAGE.replace("{erro}", "").encode("utf-8")
                self._send(200, body, "text/html; charset=utf-8")
                return

            if path == "/logout":
                self._redirect("/login", _cookie("", cookie_secure, 0))
                return

            if not self._authed():
                if path.startswith("/api/"):
                    self._send(401, b'{"error":"unauthorized"}', "application/json; charset=utf-8")
                    return
                self._redirect("/login")
                return

            if path in ("/", "/index.html"):
                self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
                return

            if path == "/app" or path.startswith("/app/"):
                self._serve_app(path)
                return

            if path == "/settings":
                from .pages import SETTINGS_PAGE

                self._send(200, SETTINGS_PAGE.encode("utf-8"), "text/html; charset=utf-8")
                return

            if path == "/api/config":
                body = json.dumps(cfg.data, ensure_ascii=False, default=str).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
                return

            if path == "/api/costs":
                from urllib.parse import parse_qs, urlparse

                from pipeline.config import Config

                from .costs_report import report

                q = parse_qs(urlparse(self.path).query)
                try:
                    days = int((q.get("days") or ["14"])[0])
                except ValueError:
                    days = 14
                body = json.dumps(report(Config.load(), db, days)).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
                return

            if path == "/api/publish":
                from pipeline.config import Config

                from .publish_report import report as publish_report

                body = json.dumps(publish_report(Config.load(), db)).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
                return

            if path == "/api/setup":
                from pipeline.config import Config

                from .setup_status import status as setup_status

                body = json.dumps(setup_status(Config.load(), db)).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
                return

            if path == "/api/events":
                self._serve_events()
                return

            mreq = re.match(r"^/api/cut/(\d+)$", path)
            if mreq:
                req = db.cut_request(int(mreq.group(1)))
                code = 200 if req else 404
                self._send(code, json.dumps(req or {}).encode(), "application/json; charset=utf-8")
                return

            if path == "/api/candidates":
                from urllib.parse import parse_qs, urlparse

                q = parse_qs(urlparse(self.path).query)
                try:
                    limit = int((q.get("limit") or ["100"])[0])
                except ValueError:
                    limit = 100
                rows = db.candidates((q.get("slug") or [None])[0], limit)
                body = json.dumps({"candidates": rows}, ensure_ascii=False).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
                return

            if path == "/api/state":
                body = json.dumps(snapshot(cfg, db), ensure_ascii=False).encode("utf-8")
                self._send(200, body, "application/json; charset=utf-8")
                return

            mavg = re.match(r"^/api/accounts/([a-z0-9][a-z0-9-]{0,31})/avatar\.png$", path)
            if mavg:
                from .accounts import avatar_path

                pic = avatar_path(cfg.work_dir, mavg.group(1))
                if pic.exists():
                    self._send_file(pic, "image/png", cache=False)
                else:
                    self._send(404, b"sem foto", "text/plain")
                return

            if path.startswith("/media/"):
                self._serve_media(path)
                return

            mcomp = re.match(
                r"^/compilado/([a-z0-9_-]{1,64})/(\d{4}-\d{2}-\d{2})(?:-([a-z]{1,20}))?\.mp4$",
                path,
            )
            if mcomp:
                from .compilation import clean_theme, output_path

                theme = clean_theme(mcomp.group(3)) if mcomp.group(3) else None
                target = output_path(out_dir, mcomp.group(1), mcomp.group(2), theme)
                if target.exists() and target.resolve().is_relative_to(out_dir):
                    self._send_file(target, "video/mp4", cache=False)
                else:
                    self._send(404, b"file missing", "text/plain")
                return

            if path.startswith("/preview/"):
                self._serve_preview(path)
                return

            self._send(404, b"not found", "text/plain")

        def do_POST(self) -> None:  # noqa: N802
            path = unquote(self.path.split("?")[0])
            # sempre drena o corpo: sobra de bytes quebra o keep-alive
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length > MAX_BODY:
                # nao le: um corpo gigante encheria a memoria. Fecha a conexao.
                self.close_connection = True
                self._send(413, b'{"ok":false,"error":"envio grande demais"}', "application/json")
                return
            body = self.rfile.read(length) if length > 0 else b""
            if not self._guard(path):
                return

            if path == "/login":
                self._handle_login(body)
                return

            if not self._authed():
                self._send(401, b"unauthorized", "text/plain")
                return

            if path == "/api/config":
                self._handle_save_config(body)
                return

            if path == "/api/preview":
                self._handle_preview(body)
                return

            if path == "/api/purge":
                from .maintenance import purge as run_purge

                try:
                    payload = json.loads(body or b"{}")
                    report = run_purge(cfg, db, dry_run=bool(payload.get("dry_run")))
                    self._send(
                        200,
                        json.dumps(report, ensure_ascii=False).encode(),
                        "application/json; charset=utf-8",
                    )
                except Exception as exc:
                    self._send(
                        500,
                        json.dumps({"error": str(exc)}).encode(),
                        "application/json; charset=utf-8",
                    )
                return

            mjob = re.match(r"^/api/publish/job/(\d+)/(cancel|retry)$", path)
            if mjob:
                job_id, action = int(mjob.group(1)), mjob.group(2)
                clip = db.cancel_job(job_id) if action == "cancel" else db.retry_job(job_id)
                out = {"ok": clip is not None, "clip": clip}
                if clip is None:
                    out["error"] = (
                        "envio ja comecou ou nao existe"
                        if action == "cancel"
                        else "envio nao falhou"
                    )
                self._send(
                    200 if clip else 409,
                    json.dumps(out).encode(),
                    "application/json; charset=utf-8",
                )
                return

            if path == "/api/compilation":
                from .compilation import build as build_compilation

                try:
                    payload = json.loads(body or b"{}")
                    out = build_compilation(
                        db,
                        cfg,
                        str(payload.get("slug") or ""),
                        payload.get("day") or None,
                        top=max(2, min(10, int(payload.get("top") or 5))),
                        theme=payload.get("theme") or None,
                        days=int(payload.get("days") or 1),
                    )
                    tail = f"-{out['theme']}" if out.get("theme") else ""
                    out["url"] = f"/compilado/{out['slug']}/{out['day']}{tail}.mp4"
                    code, out = 200, {"ok": True, **out}
                except (ValueError, TypeError) as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                except Exception as exc:
                    code, out = 500, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            if path == "/api/accounts" or path.startswith("/api/accounts/"):
                self._handle_accounts(path, body)
                return

            macc = re.match(r"^/api/streams/([^/]+)/account$", path)
            if macc:
                from . import publish_youtube as yt

                try:
                    payload = json.loads(body or b"{}")
                    raw = payload.get("account")
                    acc = None if not raw or raw == yt.DEFAULT_ACCOUNT else yt.account_id(raw)
                    ok = db.set_account(unquote(macc.group(1)), acc)
                    code, out = (
                        (200, {"ok": True})
                        if ok
                        else (404, {"ok": False, "error": "live nao existe"})
                    )
                except (ValueError, AttributeError) as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            mtpl = re.match(r"^/api/templates/([^/]+)$", path)
            if mtpl:
                self._handle_save_template(unquote(mtpl.group(1)), body)
                return

            mcut = re.match(r"^/api/streams/([^/]+)/cut$", path)
            if mcut:
                slug = unquote(mcut.group(1))
                active = {r["slug"] for r in db.streams("active")}
                if slug not in active:
                    out, code = {"ok": False, "error": "live nao esta ativa"}, 404
                else:
                    out, code = {"ok": True, "request": db.request_cut(slug)}, 202
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            mopt = re.match(r"^/api/streams/([^/]+)/options$", path)
            if mopt:
                try:
                    payload = json.loads(body or b"{}")
                    if not isinstance(payload, dict):
                        raise ValueError("corpo precisa ser um objeto")
                    db.set_stream_options(unquote(mopt.group(1)), **self._stream_opts(payload))
                    self._send(200, b'{"ok":true}', "application/json; charset=utf-8")
                except Exception as exc:
                    self._send(
                        400,
                        json.dumps({"ok": False, "error": str(exc)}).encode(),
                        "application/json; charset=utf-8",
                    )
                return
            mstpl = re.match(r"^/api/streams/([^/]+)/template$", path)
            if mstpl:
                try:
                    payload = json.loads(body or b"{}")
                    db.set_template(unquote(mstpl.group(1)), payload.get("template"))
                    self._send(200, b'{"ok":true}', "application/json; charset=utf-8")
                except Exception as exc:
                    self._send(
                        400,
                        json.dumps({"ok": False, "error": str(exc)}).encode(),
                        "application/json; charset=utf-8",
                    )
                return

            mfaces = re.match(r"^/api/clip/(\d+)/faces$", path)
            if mfaces:
                from .camera_fix import clip_faces

                try:
                    out = {"ok": True, **clip_faces(db, cfg.work_dir, int(mfaces.group(1)))}
                    code = 200
                except Exception as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            mcam = re.match(r"^/api/clip/(\d+)/camera$", path)
            if mcam:
                from .camera_fix import fix_camera

                try:
                    payload = json.loads(body or b"{}")
                    out = fix_camera(db, cfg.work_dir, int(mcam.group(1)), payload.get("face"))
                    code, out = 200, {"ok": True, **out}
                except Exception as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            mpost = re.match(r"^/api/clip/(\d+)/post$", path)
            if mpost:
                from .post_text import update_post

                try:
                    payload = json.loads(body or b"{}")
                    out = {"ok": True, **update_post(db, int(mpost.group(1)), payload)}
                    code = 200
                except (ValueError, AttributeError) as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return

            mrev = re.match(r"^/api/clip/(\d+)/review$", path)
            if mrev:
                try:
                    payload = json.loads(body or b"{}")
                    ok = db.set_review(int(mrev.group(1)), str(payload.get("status") or ""))
                    code = 200 if ok else 404
                    out = {"ok": ok, "pending": db.pending_review()}
                except (ValueError, AttributeError) as exc:
                    code, out = 400, {"ok": False, "error": str(exc)}
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")
                return
            m = re.match(r"^/api/clip/(\d+)/feedback$", path)
            if not m:
                if path == "/api/streams":
                    self._handle_add_stream(body)
                    return
                mrem = re.match(r"^/api/streams/([^/]+)/remove$", path)
                if mrem:
                    slug = unquote(mrem.group(1))
                    db.remove_stream(slug)
                    body_out = json.dumps({"ok": True, "slug": slug}).encode()
                    self._send(200, body_out, "application/json; charset=utf-8")
                    return
                mdel = re.match(r"^/api/clip/(\d+)/delete$", path)
                if mdel:
                    from .maintenance import delete_clip

                    try:
                        out = delete_clip(db, int(mdel.group(1)))
                        self._send(
                            200,
                            json.dumps({"ok": True, **out}).encode(),
                            "application/json; charset=utf-8",
                        )
                    except ValueError as exc:
                        self._send(
                            400,
                            json.dumps({"ok": False, "error": str(exc)}).encode(),
                            "application/json; charset=utf-8",
                        )
                    return
                mstop = re.match(r"^/api/streams/([^/]+)/stop$", path)
                if mstop:
                    slug = mstop.group(1)
                    db.set_stream_status(slug, "stopped")
                    body_out = json.dumps({"ok": True, "slug": slug}).encode()
                    self._send(200, body_out, "application/json; charset=utf-8")
                    return
                medit = re.match(r"^/api/clip/(\d+)/edit$", path)
                if medit:
                    from .edit import rerender

                    try:
                        payload = json.loads(body or b"{}")
                        if not isinstance(payload, dict):
                            raise ValueError("corpo precisa ser um objeto")
                        out = rerender(db, int(medit.group(1)), payload)
                        self._send(
                            200,
                            json.dumps({"ok": True, **out}).encode(),
                            "application/json; charset=utf-8",
                        )
                    except Exception as exc:
                        self._send(
                            400,
                            json.dumps({"ok": False, "error": str(exc)}).encode(),
                            "application/json; charset=utf-8",
                        )
                    return
                mpub = re.match(r"^/api/clip/(\d+)/publish$", path)
                if mpub:
                    from .publish import publish_clip

                    try:
                        state = publish_clip(db, cfg, int(mpub.group(1)))
                        code = 202
                    except Exception as exc:
                        state = {"state": "error", "error": str(exc)}
                        code = 400
                    self._send(code, json.dumps(state).encode(), "application/json; charset=utf-8")
                    return
                self._send(404, b"not found", "text/plain")
                return
            try:
                payload = json.loads(body or b"{}")
                vote = int(payload.get("vote", 0))
            except Exception:
                self._send(400, b"bad body", "text/plain")
                return
            ok = db.set_feedback(int(m.group(1)), vote)
            stats = db.feedback_stats()
            body = json.dumps({"ok": ok, **stats}).encode("utf-8")
            self._send(200 if ok else 404, body, "application/json; charset=utf-8")

        def _stream_opts(self, payload: dict[str, Any]) -> dict[str, str | None]:
            from pipeline.config import Config

            from .streams import options
            from .templates import names

            return options(
                payload.get("spoken_lang"),
                payload.get("caption_lang"),
                payload.get("template"),
                templates=names(Config.load()),
                clip_length=payload.get("clip_length"),
                note=payload.get("note"),
            )

        def _handle_add_stream(self, body: bytes) -> None:
            from .streams import add

            try:
                payload = json.loads(body or b"{}")
                url = str(payload.get("url") or "").strip()
                title = str(payload.get("title") or "").strip()
                platform = payload.get("platform") or None
                slug, sid = add(db, url, platform, title, opts=self._stream_opts(payload))
            except ValueError as exc:
                self._send(
                    400,
                    json.dumps({"ok": False, "error": str(exc)}).encode(),
                    "application/json; charset=utf-8",
                )
                return
            except Exception as exc:
                self._send(
                    500,
                    json.dumps({"ok": False, "error": str(exc)}).encode(),
                    "application/json; charset=utf-8",
                )
                return
            out = json.dumps({"ok": True, "slug": slug, "id": sid}).encode()
            self._send(200, out, "application/json; charset=utf-8")

        def do_DELETE(self) -> None:  # noqa: N802
            path = unquote(self.path.split("?")[0])
            try:
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    self.rfile.read(length)
            except ValueError:
                pass
            if not self._guard(path):
                return
            if not self._authed():
                self._send(401, b"unauthorized", "text/plain")
                return
            m = re.match(r"^/api/templates/([^/]+)$", path)
            if not m:
                self._send(404, b"not found", "text/plain")
                return
            from pipeline.config import Config, config_path, save_config
            from pipeline.util import load_json

            from .templates import delete as delete_template

            try:
                name = unquote(m.group(1))
                cfg_path = config_path()
                current = load_json(cfg_path, {}) or {}
                if not delete_template(current, name):
                    self._send(
                        400,
                        b'{"ok":false,"error":"template default"}',
                        "application/json; charset=utf-8",
                    )
                    return
                save_config(current, cfg_path)
                cfg.data = Config.load(cfg_path).data
            except Exception as exc:
                self._send(
                    400,
                    json.dumps({"ok": False, "error": str(exc)}).encode(),
                    "application/json; charset=utf-8",
                )
                return
            self._send(200, b'{"ok":true}', "application/json; charset=utf-8")

        def _handle_save_config(self, body: bytes) -> None:
            from pipeline.config import Config, config_path, save_config
            from pipeline.util import load_json

            try:
                payload = json.loads(body or b"{}")
                if not isinstance(payload, dict):
                    raise ValueError("config precisa ser um objeto")
                blocked = protected_changes(cfg.data, payload)
                if blocked:
                    raise ValueError(
                        "so pode ser alterado editando o config.json: " + ", ".join(blocked)
                    )
                path = config_path()
                current = load_json(path, {}) or {}
                merged = _sanitize_config(_deep_merge(current, payload))
                save_config(merged, path)
                cfg.data = Config.load(path).data
            except Exception as exc:
                self._send(
                    400,
                    json.dumps({"ok": False, "error": str(exc)}).encode(),
                    "application/json; charset=utf-8",
                )
                return
            self._send(200, b'{"ok":true}', "application/json; charset=utf-8")

        def _handle_preview(self, body: bytes) -> None:
            from .template_preview import preview_png

            try:
                payload = json.loads(body or b"{}")
                png = preview_png(
                    cfg,
                    str(payload.get("template") or "default"),
                    hook=str(payload.get("hook") or "NAO E POSSIVEL"),
                    layout=str(payload.get("layout") or "pip"),
                    render_override=payload.get("render") or {},
                    branding_override=payload.get("branding") or {},
                )
            except Exception as exc:
                log(f"[preview] {exc}")
                png = None
            if not png:
                self._send(500, b"preview failed", "text/plain")
                return
            self._send(200, png, "image/png")

        def _handle_accounts(self, path: str, body: bytes) -> None:
            """Contas do YouTube: criar, conectar (local) e desconectar."""
            from pipeline.config import Config, config_path
            from pipeline.util import load_json

            from . import accounts
            from . import publish_youtube as yt

            def reply(code: int, out: dict[str, Any]) -> None:
                self._send(code, json.dumps(out).encode(), "application/json; charset=utf-8")

            try:
                payload = json.loads(body or b"{}")
                if not isinstance(payload, dict):
                    raise ValueError("corpo precisa ser um objeto")
                if path == "/api/accounts":
                    cfg_path = config_path()
                    current = load_json(cfg_path, {}) or {}
                    acc = accounts.add(
                        cfg_path,
                        current,
                        str(payload.get("id") or ""),
                        payload.get("name"),
                        payload.get("handle"),
                    )
                    cfg.data = Config.load(cfg_path).data
                    return reply(200, {"ok": True, "id": acc})
                mav = re.match(r"^/api/accounts/([^/]+)/avatar$", path)
                if mav:
                    import base64

                    raw = str(payload.get("data") or "")
                    raw = raw.split(",", 1)[1] if raw.startswith("data:") else raw
                    try:
                        data = base64.b64decode(raw, validate=True)
                    except ValueError as exc:
                        raise ValueError("foto invalida") from exc
                    accounts.save_avatar(cfg.work_dir, unquote(mav.group(1)), data)
                    return reply(200, {"ok": True})
                m = re.match(r"^/api/accounts/([^/]+)/(connect|disconnect)$", path)
                if not m:
                    return reply(404, {"ok": False, "error": "nao existe"})
                acc = yt.account_id(unquote(m.group(1)))
                if m.group(2) == "disconnect":
                    return reply(200, {"ok": yt.disconnect(acc)})
                # a autorizacao abre o navegador desta maquina: painel na rede usa o terminal
                if self.server.server_address[0] not in LOOPBACK_HOSTS:
                    return reply(
                        400,
                        {
                            "ok": False,
                            "error": f"painel na rede: no servidor, rode python lance.py youtube auth --conta {acc}",
                        },
                    )
                accounts.start_connect(acc)
                return reply(202, {"ok": True, "id": acc})
            except ValueError as exc:
                return reply(400, {"ok": False, "error": str(exc)})

        def _handle_save_template(self, name: str, body: bytes) -> None:
            from pipeline.config import Config, config_path
            from pipeline.util import load_json

            from .templates import save as save_template

            try:
                payload = json.loads(body or b"{}")
                if not isinstance(payload, dict):
                    raise ValueError("corpo precisa ser um objeto")
                # mesmas faixas e opcoes do config: template nao quebra o render
                clean = _sanitize_config(
                    {
                        "render": dict(payload.get("render") or {}),
                        "branding": dict(payload.get("branding") or {}),
                    }
                )
                payload = {**payload, **clean}
                path = config_path()
                current = load_json(path, {}) or {}
                save_template(path, current, name, payload)
                cfg.data = Config.load(path).data
            except Exception as exc:
                self._send(
                    400,
                    json.dumps({"ok": False, "error": str(exc)}).encode(),
                    "application/json; charset=utf-8",
                )
                return
            self._send(200, b'{"ok":true}', "application/json; charset=utf-8")

        def _handle_login(self, body: bytes) -> None:
            from urllib.parse import parse_qs

            try:
                form = parse_qs(body.decode("utf-8", "replace"))
            except Exception:
                self._send(400, b"bad body", "text/plain")
                return
            password = (form.get("password") or [""])[0]
            ip = self.client_address[0] if self.client_address else "?"
            ok, result = auth.login(ip, password) if auth else (False, "auth indisponivel")
            if ok:
                self._redirect("/", _cookie(result, cookie_secure, auth.ttl))
                return
            msg = f'<div class="err">{result}</div>'
            body = LOGIN_PAGE.replace("{erro}", msg).encode("utf-8")
            self._send(200, body, "text/html; charset=utf-8")

        def _serve_preview(self, path: str) -> None:
            slug = path.rsplit("/", 1)[-1].removesuffix(".mp4")
            known = {r["slug"] for r in db.streams(None)}
            if slug not in known:
                self._send(404, b"unknown stream", "text/plain")
                return
            from .preview import ensure

            file = ensure(cfg, slug)
            if not file or not file.exists():
                self._send(204, b"", "video/mp4")
                return
            self._send_file(file, "video/mp4")

        def _serve_media(self, path: str) -> None:
            name = path.rsplit("/", 1)[-1]
            stem, _, ext = name.partition(".")
            try:
                clip_id = int(stem)
            except ValueError:
                self._send(400, b"bad id", "text/plain")
                return
            row = db.clip(clip_id)
            if not row or not row["path"]:
                self._send(404, b"clip not found", "text/plain")
                return

            target = Path(row["path"])
            if ext == "jpg":
                target = target.with_suffix(".jpg")
            elif ext == "faces.jpg":
                # frame da escolha de rosto (camera errada): muda a cada abertura
                target = target.with_suffix(".faces.jpg")
                if target.exists() and target.resolve().is_relative_to(out_dir):
                    self._send_file(target, "image/jpeg", cache=False)
                    return
            elif ext != "mp4":
                self._send(404, b"file missing", "text/plain")
                return
            if not target.exists() or not target.resolve().is_relative_to(out_dir):
                self._send(404, b"file missing", "text/plain")
                return

            ctype = "video/mp4" if ext == "mp4" else "image/jpeg"
            self._send_file(target, ctype, cache=True)

        def _serve_events(self) -> None:
            """Tempo real por SSE: um evento a cada mudanca no banco.

            O worker roda em outro processo, entao o painel olha marcas baratas do banco a
            cada segundo e avisa o que mudou (candidates, clips, streams, log); o navegador
            recarrega so aquilo. Ping a cada 15s; a conexao fecha em 30 min e o navegador
            reconecta sozinho. No maximo SSE_MAX conexoes abertas ao mesmo tempo.
            """
            import time as _time

            with _sse_lock:
                if _sse_open[0] >= SSE_MAX:
                    self._send(503, b'{"error":"muitas conexoes"}', "application/json")
                    return
                _sse_open[0] += 1
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.send_header("X-Accel-Buffering", "no")
                self._security_headers()
                self.end_headers()
                self.close_connection = True
                from .signal import mark as signal_mark

                def marks_now() -> dict[str, str]:
                    return {**db.change_marks(), "signal": signal_mark(cfg.work_dir)}

                last = marks_now()
                self.wfile.write(b"retry: 3000\nevent: hello\ndata: {}\n\n")
                self.wfile.flush()
                started = beat = _time.time()
                while _time.time() - started < SSE_LIFETIME_S:
                    _time.sleep(SSE_POLL_S)
                    marks = marks_now()
                    kinds = [k for k in marks if marks[k] != last.get(k)]
                    if kinds:
                        last = marks
                        data = json.dumps({"kinds": kinds})
                        self.wfile.write(f"event: change\ndata: {data}\n\n".encode())
                        self.wfile.flush()
                        beat = _time.time()
                    elif _time.time() - beat > 15:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                        beat = _time.time()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                with _sse_lock:
                    _sse_open[0] -= 1

        def _serve_app(self, path: str) -> None:
            """Painel novo (web/, React): o build em web/dist, servido em /app.

            CSP estrita: script, estilo e requisicao so deste servidor. O painel antigo
            continua em / ate o novo fazer tudo o que ele faz.
            """
            dist = (WEB_DIST).resolve()
            if not (dist / "index.html").exists():
                body = APP_NOT_BUILT.encode("utf-8")
                self._send(200, body, "text/html; charset=utf-8")
                return
            rel = path[len("/app/") :] if path.startswith("/app/") else ""
            target = (dist / rel).resolve() if rel else dist / "index.html"
            # nada fora de web/dist; rota desconhecida cai no index (o painel usa #/rota)
            if dist not in target.parents and target != dist / "index.html":
                target = dist / "index.html"
            if not target.is_file():
                target = dist / "index.html"
            ctype = APP_TYPES.get(target.suffix.lower(), "application/octet-stream")
            body = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            # os arquivos de assets/ tem hash no nome: podem ficar em cache; o index nao
            immutable = "/assets/" in target.as_posix()
            self.send_header(
                "Cache-Control", "public, max-age=31536000, immutable" if immutable else "no-store"
            )
            self._security_headers(APP_CSP)
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, file: Path, ctype: str, cache: bool = False) -> None:
            """Arquivo em pedacos, com suporte a Range.

            Sem Range o player do navegador nao consegue pular para o meio do video (o
            Safari nem toca), e o arquivo inteiro ia para a memoria antes de responder.
            """
            size = file.stat().st_size
            wanted = parse_range(self.headers.get("Range"), size)
            if wanted == "invalid":
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self._security_headers()
                self.end_headers()
                return
            start, end = wanted if wanted else (0, size - 1)
            length = end - start + 1 if size else 0
            self.send_response(206 if wanted else 200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            self.send_header("Accept-Ranges", "bytes")
            if wanted:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Cache-Control", "public, max-age=3600" if cache else "no-store")
            self._security_headers()
            self.end_headers()
            with file.open("rb") as fh:
                fh.seek(start)
                left = length
                while left > 0:
                    chunk = fh.read(min(256 * 1024, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)

    return Handler


def parse_range(header: str | None, size: int) -> tuple[int, int] | str | None:
    """'bytes=100-199' -> (100, 199). None sem Range valido para usar; 'invalid' quando
    o pedido cai fora do arquivo (vira 416). So um intervalo: e o que players pedem."""
    if not header or not header.startswith("bytes=") or size <= 0:
        return None
    spec = header[len("bytes=") :].split(",", 1)[0].strip()
    first, _, last = spec.partition("-")
    try:
        if first == "":  # 'bytes=-500': os ultimos 500
            n = int(last)
            if n <= 0:
                return "invalid"
            return max(0, size - n), size - 1
        start = int(first)
        end = int(last) if last else size - 1
    except ValueError:
        return None
    if start >= size or start > end:
        return "invalid"
    return start, min(end, size - 1)


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Cliente fechando conexao (reload da pagina, video trocando) nao e erro."""
        return


def lan_ip() -> str:
    """IP desta maquina na rede de casa (o que o celular digita); 127.0.0.1 sem rede.

    connect em UDP so escolhe a interface de saida: nenhum pacote sai.
    """
    import socket

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        return str(sock.getsockname()[0])
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def serve(
    cfg: Any,
    db: DB,
    port: int = 8787,
    open_browser: bool = True,
    host: str = "127.0.0.1",
    auth: Any = None,
    cookie_secure: bool = False,
    open_path: str = "/",
) -> None:
    httpd = _Server((host, port), _handler(cfg, db, auth, cookie_secure))
    shown = "127.0.0.1" if host in ("0.0.0.0", "::") else host
    url = f"http://{shown}:{port}/"
    if auth is not None and auth.enabled:
        log(f"[painel] {url}  (senha ativa, ctrl+c para sair)")
    else:
        log(f"[painel] {url}  (SEM SENHA — apenas local)")
    if open_browser:
        target = url.rstrip("/") + open_path
        threading.Timer(1.0, lambda: webbrowser.open(target)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        log("[painel] encerrado")
    finally:
        httpd.server_close()
