/* Thymos Studio: games (story + feelings + memory), characters, creator, settings.
   Phone-first: one column, big touch targets, technical details hidden until asked. */
(function(){
const css = `
#page-studio{display:block;max-width:860px;margin:0 auto;padding:18px 16px 90px}
.tv-warn{font-size:13px;color:var(--bad)}
.tv-seg{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(58px,1fr);overflow-x:auto;scrollbar-width:none;gap:2px;margin:0 0 16px;background:var(--chip);padding:4px;border-radius:12px;border:1px solid var(--line);position:sticky;top:var(--hdr,0px);z-index:5}
.tv-seg button{border:none;background:none;padding:9px 2px;font-weight:600;font-size:clamp(11px,3.1vw,14px);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--muted);border-radius:7px}
.tv-seg button.on{background:var(--panel);color:var(--ink);box-shadow:var(--shadow)}
.tv-sub{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;gap:2px;background:var(--chip);padding:3px;border-radius:9px}
.tv-sub button{border:none;background:none;padding:7px 2px;font-weight:600;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--muted);border-radius:6px}
.tv-sub button.on{background:var(--panel);color:var(--ink);box-shadow:var(--shadow)}
.tv-list,.tv-story{grid-template-columns:minmax(0,1fr)}
#page-studio .card{min-width:0}
.tv-list{display:grid;gap:8px}
.tv-item{display:flex;gap:12px;align-items:center;padding:12px;cursor:pointer}
.tv-item{transition:border-color .12s,transform .12s}
.tv-item:hover{border-color:var(--accent);transform:translateY(-1px)}
.tv-ava{width:46px;height:46px;border-radius:50%;background:linear-gradient(135deg,var(--chip-on),color-mix(in srgb,var(--chip-on) 60%,#8b5cf6 25%));color:var(--accent);display:grid;place-items:center;font-weight:700;flex:0 0 auto;overflow:hidden;font-size:18px}
.tv-item .b{flex:1;min-width:0}
.tv-item .n{font-weight:650}
.tv-item .s{color:var(--muted);font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tv-head{display:flex;align-items:center;gap:8px;margin-bottom:10px}
.tv-head h2{font-size:17px;margin:0;flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tv-tools{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:14px}
.tv-tools .primary{grid-column:1/-1;width:100%}
.tv-story{display:grid;gap:14px}
.tv-turn .u{color:var(--muted);font-size:13.5px;border-left:3px solid var(--line);padding-left:10px;white-space:pre-wrap}
.tv-turn .u b{color:var(--ink);font-weight:600}
.tv-turn .r{margin-top:8px;font-size:15px;line-height:1.6}
.tv-turn .r p{margin:0 0 8px}
.tv-turn .r em{color:var(--muted)}
.tv-turn .meta{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin-top:2px}
.tv-chip{font-size:11.5px;padding:2px 8px;border-radius:999px;background:var(--chip);color:var(--muted)}
.tv-chip.m{background:var(--chip-on);color:var(--ink)}
.tv-link{background:none;border:none;color:var(--accent);padding:2px 4px;font-size:12.5px}
.tv-why{display:none;gap:6px;flex-wrap:wrap;margin-top:4px}
.tv-why.on{display:flex}
.tv-sheet{position:fixed;inset:0;background:rgba(8,6,12,.55);backdrop-filter:blur(3px);z-index:30;display:flex;align-items:flex-end;justify-content:center}
.tv-sheet .in{background:var(--panel);width:100%;max-width:820px;max-height:88vh;overflow:auto;border-radius:16px 16px 0 0;padding:16px}
.tv-sheet h3{margin:0 0 10px;font-size:16px;display:flex;align-items:center}
.tv-sheet h3 span{flex:1}
.tv-slider{display:grid;grid-template-columns:110px 1fr 40px;gap:8px;align-items:center;margin:6px 0;font-size:13.5px}
.tv-slider .v{text-align:right;color:var(--muted);font-variant-numeric:tabular-nums}
.tv-slider small{grid-column:1/-1;color:var(--muted);margin-top:-6px;font-size:11.5px}
.tv-mem{padding:9px 0;border-bottom:1px solid var(--line);font-size:13.5px}
.tv-mem.h .tx{text-decoration:line-through;color:var(--muted)}
.tv-mem .c{display:flex;gap:6px;margin-top:6px;align-items:center;flex-wrap:wrap}
.tv-mem .c .icon{margin-left:auto}
.tv-mem .c[hidden]{display:none}
.tv-mem .tx{cursor:pointer}
.tv-mem .b{font-size:12px;margin-right:5px;color:var(--accent)}
.tv-mem .b.hurt{color:var(--bad)}
.tv-subbar{position:sticky;top:calc(var(--hdr,0px) + var(--seg,52px));z-index:4;background:var(--bg);padding:8px 0 2px}
.tv-mini{display:inline-flex;background:var(--chip);border-radius:8px;padding:2px}
.tv-mini button{border:none;background:none;padding:3px 9px;border-radius:6px;font-size:12px;color:var(--muted)}
.tv-mini button.on{background:var(--chip-on);color:var(--ink)}
.tv-pl{display:flex;gap:10px;align-items:center;padding:8px 0;border-bottom:1px solid var(--line);cursor:pointer}
.tv-pl small{display:block;color:var(--muted);font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:60vw}
.tv-18{background:var(--bad,#c0392b);color:#fff;font-weight:700;margin-right:6px}
.tv-fact{display:flex;gap:8px;align-items:center;padding:6px 0;border-bottom:1px solid var(--line);font-size:13.5px}
.tv-fact span{flex:1}
.tv-fact.h span{text-decoration:line-through;color:var(--muted)}
.tv-field{margin-top:10px}
.tv-field textarea{min-height:90px}
.tv-opts{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.tv-grid2{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.tv-empty{color:var(--muted);text-align:center;padding:30px 10px}
details.tv-d{border:1px solid var(--line);border-radius:8px;padding:8px 10px;margin-top:8px}
details.tv-d summary{cursor:pointer;font-weight:600}
.sw{display:flex;gap:8px;align-items:center;font-size:13.5px}
.sw input{width:auto}
.kv code{background:var(--chip);padding:4px 8px;border-radius:5px;overflow-wrap:anywhere}
.console{margin:8px 0 0;max-height:300px;overflow:auto;background:var(--bg);border:1px solid var(--line);border-radius:7px;padding:8px;font:11.5px/1.45 ui-monospace,Consolas,monospace;white-space:pre-wrap;word-break:break-word}
.cx-qr{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
#tv-model a{color:var(--accent)}
#tv-phone code,#tv-model code{background:var(--chip);padding:1px 5px;border-radius:4px;overflow-wrap:anywhere}
#page-studio .card{overflow-wrap:anywhere}
.cx-code{width:170px;height:170px;flex:0 0 auto;border-radius:10px;overflow:hidden;background:#fff}
.cx-code svg{width:100%;height:100%;display:block}
.cx-qr .hint{flex:1;min-width:200px}
a.chip{text-decoration:none;text-align:center;padding:8px 6px}
.tv-sec{margin-top:14px}
.mem-s{display:inline-block;width:34px;height:5px;border-radius:3px;background:var(--chip);vertical-align:middle;margin-right:6px;overflow:hidden}
.mem-s i{display:block;height:100%;background:var(--accent)}
.mem-f{display:flex;flex-wrap:wrap;gap:4px;margin-top:5px}.mem-f span{font-size:12px;background:var(--chip);border-radius:6px;padding:1px 7px;color:var(--muted)}
#tvWarn:not(:empty){margin-bottom:12px}
.adm-list{display:grid;gap:8px;margin-top:12px}
.adm-t{padding:10px 14px}
.adm-t.on{border-color:color-mix(in srgb,var(--accent) 45%,var(--line))}
.adm-h{display:flex;gap:6px;align-items:center;flex-wrap:wrap;cursor:pointer}
.adm-u{color:var(--muted);font-size:13px;margin-top:4px;cursor:pointer;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.adm-t.on .adm-u{white-space:normal}
.adm-grid{display:grid;grid-template-columns:1fr 1fr;gap:14px 18px;margin-top:12px;padding-top:12px;border-top:1px solid var(--line)}
.adm-grid section{min-width:0}.adm-grid .wide{grid-column:1/-1}
@media (max-width:700px){.adm-grid{grid-template-columns:1fr}}
.adm-reply{font-size:14px;line-height:1.55}.adm-reply p{margin:0 0 6px}.adm-reply em{color:var(--muted)}
.adm-kv{display:grid;grid-template-columns:120px 1fr;gap:8px;font-size:13px;padding:3px 0;align-items:baseline}
.adm-kv>span{color:var(--muted)}
.adm-bar{display:inline-block;width:110px;height:6px;border-radius:3px;background:var(--chip);vertical-align:middle;overflow:hidden}
.adm-bar i{display:block;height:100%;background:var(--accent)}
.adm-tab{width:100%;border-collapse:collapse;font-size:13px}
.adm-tab th{text-align:left;color:var(--muted);font-weight:600;font-size:11.5px;padding:4px 6px;border-bottom:1px solid var(--line)}
.adm-tab td{padding:6px;border-bottom:1px solid var(--line);vertical-align:top}
.tv-sec h4{margin:0 0 2px;font-size:15px;font-weight:650}
.tv-sec>.hint:first-of-type{margin-bottom:12px}
.tv-sec .sub{margin-top:14px}
.tv-cnt{float:right;font-weight:500;text-transform:none;letter-spacing:0}
.tv-gene{display:flex;align-items:center;gap:10px;padding:7px 0;border-bottom:1px solid var(--line);font-size:13.5px}
.tv-gene:last-child{border-bottom:none}
.tv-gene>span{flex:1;min-width:0}
.tv-gene small{display:block;color:var(--muted);font-size:11.5px}
.tv-multi .rows{display:grid;gap:6px}
.tv-mrow{display:flex;gap:6px;align-items:center;position:relative}
.tv-mrow::before{content:"";width:6px;height:6px;border-radius:50%;background:var(--accent);opacity:.7;flex:0 0 auto;margin:0 4px}
.tv-mrow .icon{background:none;border-color:transparent;color:var(--muted);opacity:.6}
.tv-mrow .icon:hover{opacity:1;color:var(--bad)}
.tv-add{margin:6px 0 0 18px;background:none;border:1px dashed var(--line);color:var(--muted);padding:4px 12px;font-size:13px}
.tv-add:hover{color:var(--accent);border-color:var(--accent)}
.tv-go{position:sticky;bottom:12px;margin-top:16px;z-index:6}
.tv-go .card{display:flex;gap:12px;align-items:center;padding:10px 12px;box-shadow:0 8px 30px rgba(0,0,0,.25)}
.tv-go .primary{width:auto;flex:0 0 auto;padding:10px 22px}
.tv-go .hint{flex:1}
@media (max-width:520px){ header{flex-wrap:wrap;gap:8px;padding:10px 14px} header .vram{display:none} .tv-tools button{font-size:13px;padding:7px 8px} }
`;
document.head.appendChild(Object.assign(document.createElement("style"), {textContent: css}));

const root = document.getElementById("page-studio");
const gone = r => { if(r.status===401){ location.reload(); return true; } };   // access reset: reload shows the «scan the QR» page
const J = async u => { const r = await fetch(u); if(gone(r)) return new Promise(()=>{}); const j = await r.json(); if(!r.ok) throw new Error(j.error||r.status); return j; };
const P = async (u, b={}) => { const r = await fetch(u, {method:"POST", body:JSON.stringify(b)}); if(gone(r)) return new Promise(()=>{}); const j = await r.json().catch(()=>({})); if(!r.ok) throw new Error(j.error||r.status); return j; };
const e = s => esc(s==null?"":String(s));
const initial = s => (s||"?").trim().charAt(0).toUpperCase();
const when = t => { if(!t) return ""; const d=new Date(t), n=new Date(); const hm=d.toTimeString().slice(0,5);
  return d.toDateString()===n.toDateString()?`сегодня ${hm}`:`${d.getDate()}.${String(d.getMonth()+1).padStart(2,"0")} ${hm}`; };
function rp(text){                 // roleplay text -> paragraphs, *actions* in italics
  return e(text).split(/\n\s*\n/).map(p=>"<p>"+p.replace(/\*([^*]+)\*/g,"<em>$1</em>").replace(/\n/g,"<br>")+"</p>").join("");
}
function toast(msg){ const t=document.createElement("div"); t.className="card"; t.style.cssText="position:fixed;top:14px;left:50%;transform:translateX(-50%);z-index:40;padding:8px 14px";
  t.textContent=msg; document.body.appendChild(t); setTimeout(()=>t.remove(),2600); }
function sheet(title, html, onMount){
  const s=document.createElement("div"); s.className="tv-sheet";
  s.innerHTML=`<div class="in"><h3><span>${e(title)}</span><button class="icon" data-x>✕</button></h3>${html}</div>`;
  s.onclick=ev=>{ if(ev.target===s||ev.target.closest("[data-x]")) s.remove(); };
  document.body.appendChild(s); onMount&&onMount(s.querySelector(".in"), ()=>s.remove()); return s;
}

const FEEL=[["warmth","тепло","насколько ей с тобой тепло"],["playful","игривость","настроение подкалывать и флиртовать"],
  ["irritation","раздражение","остывает за часы"],["anxiety","тревога","неуверенность, уязвимость"],
  ["trust_pos","доверие","копится медленно, открывает личное"],["trust_neg","обида","не стирается, только перевешивается"]];
const GENES=[["tease","колкость","как часто подкалывает"],["vulnerability","ранимость","как сильно задевает давление и грубость"],
  ["lie_intolerance","нетерпимость ко лжи","как остро реагирует на враньё"],["pace_sensitivity","«не торопи»","как злит спешка"],
  ["flirt_appetite","флирт","тяга к флирту (влияет слабо)"],["grudge","злопамятность","как надолго остаётся обида"],
  ["self_preservation","порог ухода","чем выше, тем труднее довести до ухода навсегда"],["openness","открытость","как быстро рассказывает о себе"],
  ["loneliness","тяга к общению","как тянется к тёплому разговору"]];

/* ---------------- skeleton ---------------- */
root.innerHTML = `
<div class="tv-warn" id="tvWarn"></div>
<nav class="tv-seg" id="tvSeg"><button data-s="games" class="on">Игры</button><button data-s="chars">Персонажи</button><button data-s="memory">Память</button><button data-s="admin">Ядро</button><button data-s="create">Создать</button><button data-s="settings">Настройки</button><button data-s="model" data-local>Модель</button><button data-s="phone" data-local>Телефон</button></nav>
<section id="tv-games"></section><section id="tv-chars" hidden></section><section id="tv-memory" hidden></section><section id="tv-admin" hidden></section><section id="tv-create" hidden></section><section id="tv-settings" hidden></section><section id="tv-model" hidden></section><section id="tv-phone" hidden></section>`;
let section="games";
root.querySelectorAll("#tvSeg button").forEach(b=>b.onclick=()=>go(b.dataset.s));
function go(s){ section=s; root.querySelectorAll("#tvSeg button").forEach(b=>b.classList.toggle("on",b.dataset.s===s));
  ["games","chars","memory","admin","create","settings","model","phone"].forEach(x=>root.querySelector("#tv-"+x).hidden=x!==s);
  ({games:showGames, chars:showChars, memory:showMemory, admin:showAdmin, create:showCreate, settings:showSettings, model:showModel, phone:showPhone})[s](); }

/* ---------------- core health: shown only when something is wrong ---------------- */
let px=null;
async function proxyRefresh(){
  try{ px=await J("/api/studio/status"); px.app=await J("/api/status"); }catch(err){ return; }
  const w=[]; if(!px.reachable) w.push("ядро не отвечает — чат не получит ответов");
  if(px.sensor==="local"){ if(!px.ollama) w.push("Ollama не запущена"); else if(!px.sensor_ok) w.push("нет модели датчика "+px.sensor_model); } if(!px.key_ok) w.push("нет ключа модели (Модель)");
  if(px.app.memory_model==="loading") w.push("скачиваю модель памяти (~2 ГБ), один раз — первый ход подождёт");
  const el=root.querySelector("#tvWarn");
  el.innerHTML=w.length?`<div class="card" style="border-color:var(--bad)">⚠ ${w.map(e).join(" · ")}${!px.reachable?' <button class="tv-link" id="tvRe">перезапустить</button>':""}</div>`:"";
  const r=el.querySelector("#tvRe"); if(r) r.onclick=async()=>{ r.disabled=true; try{ await P("/api/studio/restart"); }catch(err){ try{ await P("/api/studio/start"); }catch(e2){ toast(e2.message); } } setTimeout(proxyRefresh,1500); };
}

/* ---------------- games ---------------- */
let chat=null, pendingSheet=null;
async function showGames(){
  const box=root.querySelector("#tv-games");
  if(chat) return openChat(chat);
  let list=[]; try{ list=await J("/api/studio/chats2"); }catch(err){}
  box.innerHTML=list.length?`<div class="tv-list">${list.map(c=>`<div class="card tv-item" data-id="${e(c.id)}">
      <div class="tv-ava">${e(initial(c.name))}</div><div class="b"><div class="n">${e(c.name)}</div><div class="s">${e(c.last.replace(/\*/g,""))}</div></div>
      <div class="hint" style="text-align:right">${e(when(c.t))}<br>${c.turns} ход.</div></div>`).join("")}</div>`
    :`<div class="tv-empty">Пока ни одной игры.<br>Начни чат с персонажем во вкладке «Чаты».<br><br><button class="primary" id="gConnect" style="width:auto">К чатам</button></div>`;
  const gc=box.querySelector("#gConnect"); if(gc) gc.onclick=()=>{ location.hash="#chat"; };
  box.querySelectorAll(".tv-item").forEach(x=>x.onclick=()=>openChat(x.dataset.id));
}
async function openChat(id, keepScroll){
  chat=id; const box=root.querySelector("#tv-games");
  let s; try{ s=await J("/api/studio/story?id="+encodeURIComponent(id)); }catch(err){ chat=null; return showGames(); }
  const y=window.scrollY;
  box.innerHTML=`<div class="tv-head"><button class="icon" id="tvBack">←</button><h2>${e(s.name)}</h2><span class="hint">${s.turns.length} ход.</span></div>
   <div class="tv-tools"><button id="tvFeel">Чувства</button><button id="tvMem">Память</button><button id="tvDay">Её день</button><button id="tvDiary">Дневник</button><button id="tvPl">Игрок: ${e(s.user)}</button></div>
   ${bodyBar(s.body)}
   <div class="tv-story">${s.turns.slice().reverse().map(t=>`<div class="tv-turn" data-i="${t.i}">
     <div class="u"><b>${e(s.user)}:</b> ${e(t.user)}</div>
     <div class="r">${rp(t.reply)}</div>
     <div class="meta">${t.mode?`<span class="tv-chip m">${e(t.mode)}</span>`:""}${t.mask?`<span class="tv-chip">маска</span>`:""}
       <button class="tv-link" data-why>почему?</button></div>
     <div class="tv-why">${t.why.concat(t.noticed.map(n=>"заметила: "+n)).map(w=>`<span class="tv-chip">${e(w)}</span>`).join("")||`<span class="tv-chip">ничего особенного — обычный ход</span>`}${+t.tries>1?`<span class="tv-chip">попыток: ${t.tries}</span>`:""}</div>
   </div>`).join("")}</div>
   <div style="margin-top:20px;text-align:center"><button id="tvDel" style="color:var(--bad)">Удалить эту игру из ядра</button></div>`;
  window.scrollTo(0,keepScroll?y:0);                      // newest turn is on top
  box.querySelector("#tvBack").onclick=()=>{ chat=null; showGames(); window.scrollTo(0,0); };
  box.querySelectorAll("[data-why]").forEach(b=>b.onclick=()=>b.closest(".tv-turn").querySelector(".tv-why").classList.toggle("on"));
  box.querySelector("#tvFeel").onclick=()=>feelings(s);
  box.querySelector("#tvMem").onclick=()=>memory(id,"facts");
  box.querySelector("#tvDay").onclick=()=>memory(id,"day");
  box.querySelector("#tvDiary").onclick=()=>memory(id,"diary");
  box.querySelector("#tvPl").onclick=async()=>{ const pl=await J("/api/studio/players");
    sheet("Кто играет в этой игре", `<div class="hint">Имя и особенности этого профиля ядро подставит со следующего хода.</div>
      ${pl.players.map(x=>`<div class="tv-pl" data-id="${e(x.id)}"><div class="tv-ava">${e(initial(x.name))}</div><div><b>${e(x.name)}</b>${x.id===s.player?' <span class="tv-chip m">сейчас</span>':""}<small>${e(x.about||"без описания")}</small></div></div>`).join("")}
      <div class="hint" style="margin-top:10px">Профили создаются и правятся в «Настройках».</div>`,
      (el,close)=>el.querySelectorAll(".tv-pl").forEach(r=>r.onclick=async()=>{ await P("/api/studio/chat_player",{id,player:r.dataset.id}); close(); openChat(id,true); })); };
  if(pendingSheet){ const ps=pendingSheet; pendingSheet=null;
    ({memory:()=>memory(id), feel:()=>feelings(s)})[ps]?.(); }
  box.querySelector("#tvDel").onclick=async()=>{ if(!confirm("Удалить состояние ядра, память и журнал этой игры? Переписка останется; ядро начнёт эту игру с чистого листа.")) return;
    await P("/api/studio/chat_delete",{id}); chat=null; showGames(); };
}
// her body in a live scene (core: engine.body_step): what the core keeps, as meters
const BODY=[["fatigue","усталость"],["hunger","голод"],["cold","холод"],["pain","боль"],["fear","страх"]];
function bodyBar(b){
  if(!b) return "";
  return `<div class="tv-why on" style="margin:8px 0">${BODY.map(([k,n])=>`<span class="tv-chip${b[k]>=0.55?" m":""}">${n} ${Math.round((b[k]||0)*100)}%${k==="fear"&&b.fear_of&&b.fear>=0.2?" · "+e(b.fear_of):""}</span>`).join("")}</div>`;
}
function feelings(s){
  const f=s.feelings||{};
  sheet("Чувства · "+s.name, FEEL.map(([k,n,h])=>`<div class="tv-slider"><span>${n}</span><input type="range" min="0" max="1" step="0.01" value="${f[k]??0}" data-k="${k}"><span class="v">${(+(f[k]??0)).toFixed(2)}</span><small>${h}</small></div>`).join("")
    +`<p class="hint">Ядро продолжит с этих значений на следующем ходу.</p><button class="primary" data-save>Сохранить</button>`,
    (el,close)=>{ el.querySelectorAll("input").forEach(i=>i.oninput=()=>i.nextElementSibling.textContent=(+i.value).toFixed(2));
      el.querySelector("[data-save]").onclick=async()=>{ const vals={}; el.querySelectorAll("input").forEach(i=>vals[i.dataset.k]=+i.value);
        await P("/api/studio/feelings",{id:s.id,vals}); toast("Сохранено"); close(); }; });
}
// ---- memory: one game picker, then sub-tabs: her memories / her day / the summary
function memory(id,tab){ memChat=id; if(tab) memTab=tab; go("memory"); window.scrollTo(0,0); }
let memChat=null, memTab="facts", memQ="";   // memTab: facts | day | diary | summary; memQ: search in her memories
const mini=(cls,opts,cur)=>`<span class="tv-mini ${cls}">${opts.map(([v,n])=>`<button data-v="${v}"${String(v)===String(cur)?' class="on"':""}>${n}</button>`).join("")}</span>`;
const KIND={fact:"факт",episode:"эпизод",intention:"намерение"};
function factsTab(m){                                   // the ev2 tree: leaves grouped by «center › group», strongest first
  const q=memQ.toLowerCase(), t=m.tree.filter(x=>!q||(x.path+" "+x.title+" "+x.gist+" "+x.frags.join(" ")).toLowerCase().includes(q));
  const groups={}; t.forEach(x=>(groups[x.path]=groups[x.path]||[]).push(x));
  const leaf=x=>`<div class="tv-mem"><div class="tx"><span class="mem-s" title="сила следа ${x.strength}"><i style="width:${Math.round(x.strength*100)}%"></i></span>
      ${x.valence>=0.2?'<span class="b">♥</span>':x.valence<=-0.2?'<span class="b hurt">⚡</span>':""}${x.deep?'<span class="b" title="тайное: только при глубоком доверии">🔒</span>':""}<b>${e(x.title)}</b>
      <span class="tv-chip">${KIND[x.kind]||e(x.kind)}</span>${x.turn?`<span class="tv-chip">ход ${x.turn}</span>`:""}
      ${x.gist?`<div class="hint" style="margin-top:3px">${e(x.gist)}</div>`:""}${x.frags.length?`<div class="mem-f">${x.frags.map(f=>`<span>${e(f)}</span>`).join("")}</div>`:""}</div></div>`;
  return `<div class="card stack" style="margin-top:12px">
    <input id="mQ" placeholder="Поиск по воспоминаниям" value="${e(memQ)}">
    <div class="hint">Её дерево памяти (ev2): что она помнит и насколько ярко. Полоска — сила следа: тускнеет со временем, крепнет, когда вспоминает.
      ♥ тёплое · ⚡ задело · 🔒 тайное. Новые листья дописываются каждые 5 ходов.</div>
    ${Object.entries(groups).sort((a,b)=>a[0].localeCompare(b[0],"ru")).map(([p,xs])=>`<details class="tv-d"${q||Object.keys(groups).length<=4?" open":""}><summary>${e(p||"—")} · ${xs.length}</summary>${xs.map(leaf).join("")}</details>`).join("")
      ||`<div class="hint">${m.tree.length?"Ничего не нашлось.":"Дерево появится на первом ходу, когда у персонажа есть профиль ядра."}</div>`}</div>`;
}
function diaryTab(m){                                   // her diary (core/diary.py): newest entry first
  const d=m.diary||[];
  return `<div class="card stack" style="margin-top:12px"><label class="t">Её дневник</label>
    <div class="hint">Когда ты не пишешь пару часов, она пишет запись о вечере (не чаще раза в её день). Последняя мысль из записи остаётся у неё на душе ещё несколько ходов — голос её не пересказывает, но тон она задаёт.</div>
    ${d.map(x=>`<div class="tv-mem"><div class="tx"><b>${e(x.day)}</b> · <span class="hint">${e(when(x.created))}</span><div style="white-space:pre-wrap;margin-top:6px">${e(x.text)}</div>${x.thought?`<div class="hint" style="margin-top:6px">На душе: <i>${e(x.thought)}</i></div>`:""}</div>
      <div class="c"><button class="icon" data-dd="${e(x.created)}" title="Удалить запись">✕</button></div></div>`).join("")||'<div class="hint">Записей пока нет.</div>'}</div>`;
}
function summaryTab(m){
  const s=m.summary;
  return `<div class="card stack" style="margin-top:12px"><label class="t">Сводка прошлых событий</label>
    ${s?`<div class="hint">Покрывает ${s.covered} сообщений · ${e(when(s.created))}</div><textarea id="mSum" style="min-height:220px">${e(s.text)}</textarea>
      <div class="actions"><button id="mSumS">Сохранить сводку</button><button id="mRe">Пересобрать с нуля</button></div>`
      :'<div class="hint">Сводка появится, когда в игре будет больше 30 сообщений.</div>'}</div>`;
}
async function showMemory(){
  const box=root.querySelector("#tv-memory");
  let list=[]; try{ list=await J("/api/studio/chats2"); }catch(err){}
  if(!list.length){ box.innerHTML='<div class="card"><div class="hint">Игр пока нет: память появится после первого хода в чате.</div></div>'; return; }
  if(!list.some(c=>c.id===memChat)) memChat=(chat&&list.some(c=>c.id===chat))?chat:list[0].id;
  const id=memChat, m=await J("/api/studio/memory?id="+encodeURIComponent(id));
  const TABS=[["facts",`Воспоминания · ${m.tree.length}`],["day","Её день"],["diary",`Дневник · ${(m.diary||[]).length}`],["summary","Сводка"]];
  const body=({facts:factsTab, day:m=>lifeCard(m.life), diary:diaryTab, summary:summaryTab}[memTab]||(()=>""))(m);
  box.innerHTML=`<div class="card stack">
    <div class="tv-field"><span class="hint">Игра</span><select id="mChat">${list.map(c=>`<option value="${e(c.id)}"${c.id===id?" selected":""}>${e(c.name)} · ${c.turns} ход. · ${e(when(c.t))}</option>`).join("")}</select></div>
    </div><div class="tv-subbar"><div class="tv-sub" id="mTabs">${TABS.map(([k,n])=>`<button data-t="${k}"${k===memTab?' class="on"':""}>${n}</button>`).join("")}</div></div>${body}`;
  const seg=root.querySelector(".tv-seg"); if(seg) document.documentElement.style.setProperty("--seg",seg.offsetHeight+"px");   // sub-tabs stick under it
  const q=sel=>box.querySelector(sel), on=(sel,f)=>{ const el=q(sel); if(el) el.onclick=f; };
  const save=d=>P("/api/studio/memory",Object.assign({id},d));
  const send=async d=>{ const y=window.scrollY; await save(d); await showMemory(); window.scrollTo(0,y); };   // change and redraw in place
  q("#mChat").onchange=ev=>{ memChat=ev.target.value; showMemory(); };
  box.querySelectorAll("#mTabs button").forEach(b=>b.onclick=()=>{ memTab=b.dataset.t; showMemory(); });
  // memories: search keeps the cursor
  const mq=q("#mQ"); if(mq) mq.oninput=()=>{ memQ=mq.value; const pos=mq.selectionStart; showMemory().then(()=>{ const n=q("#mQ"); if(n){ n.focus(); n.setSelectionRange(pos,pos); } }); };
  // summary
  on("#mSumS",async()=>{ await save({summary_id:m.summary.id,summary_text:q("#mSum").value}); toast("Сводка сохранена"); });
  on("#mRe",()=>{ if(confirm("Удалить сводку? Она соберётся заново на следующем ходу.")) send({recompact:1}); });
  // diary
  box.querySelectorAll("[data-dd]").forEach(b=>b.onclick=()=>{ if(confirm("Удалить эту запись дневника?")) send({diary_delete:b.dataset.dd}); });
  // her day
  on("#lSave",async()=>{ await save({life_goal:q("#lGoal").value,life_week:q("#lWeek").value}); toast("Цели сохранены"); });
  on("#lReset",()=>{ if(confirm("Собрать её день заново? Новый план появится на следующем ходу (один короткий вызов модели).")) send({life_reset:1}); });
}
// her own day (core/life.py): what she does now, her goals, what happened to her today and whether she has told it
const hm=h=>{ h=((+h)%24+24)%24; return String(Math.floor(h)).padStart(2,"0")+":"+String(Math.round((h%1)*60)%60).padStart(2,"0"); };
const BUSY=["свободна","занята, урывками","почти не пишет"];
function lifeCard(L){
  if(!L) return '<div class="card" style="margin-top:12px"><label class="t">Её день</label><div class="hint">Появится на первом ходу в переписке: один раз в её день модель пишет ей расписание, цели и пару событий. В живой сцене выключено.</div></div>';
  const n=L.now, mood=n?(n.mood>=0.2?"хорошее":n.mood<=-0.2?"так себе":"ровное"):"";
  const ev=L.day.events.slice().reverse().map(x=>{ const st=L.told.includes(x.id)?"рассказала":(n&&x.at<=n.lhour?"ещё не рассказала":"ещё не случилось");
    return `<div class="tv-mem"><div class="tx"><b>${hm(x.at)}</b> ${e(x.what)} ${x.mood>=0.3?"🙂":x.mood<=-0.3?"🙁":""}</div><div class="c"><span class="tv-chip">${st}</span></div></div>`; }).join("");
  const sch=L.day.schedule.map(x=>{ const on=n&&x.from<=n.lhour&&n.lhour<x.to;
    return `${on?"<b>":""}${hm(x.from)}–${hm(x.to)} ${e(x.activity)} · ${e(x.place)}${x.busy?` · ${BUSY[x.busy]}`:""}${x.aim?` — <i>${e(x.aim)}</i>`:""}${on?"</b>":""}`; }).join("<br>");
  return `<div class="card stack" style="margin-top:12px"><label class="t">Её день · ${e(L.day.date)}</label>
    <div class="hint">${n?`Сейчас у неё ${n.time}: ${e(n.activity)} (${BUSY[n.busy]||""}); настроение дня ${mood}.`:"Это прошлый день: новый соберётся на первом ходу сегодня."}
      Расписание и события придумывает модель по канону, но решения (доверие, режим, просьбы) остаются за ядром; события чуть-чуть сдвигают её настроение.</div>
    <div class="tv-field"><span class="hint">Цель на сегодня</span><input id="lGoal" value="${e(L.day.goal||"")}"></div>
    <div class="tv-field"><span class="hint">Цель на неделю${L.week&&L.week.since?` (с ${e(L.week.since)})`:""}</span><input id="lWeek" value="${e((L.week&&L.week.text)||"")}"></div>
    <div><span class="hint">События дня</span>${ev||'<div class="hint">нет</div>'}</div>
    <details class="tv-d"><summary>Расписание (${L.day.schedule.length})</summary><div class="hint" style="margin-top:8px">${sch}</div></details>
    <div class="actions"><button id="lSave">Сохранить цели</button><button id="lReset">Новый день</button></div></div>`;
}
/* ---------------- core admin: every turn and why ---------------- */
let admChat=null, admWatch=null, admOpen=new Set(), admFirst=true;   // the newest turn opens on the first visit
const SENS=[["insult","оскорбление"],["care","забота"],["flirt","флирт"],["pressure","давление"],["disclosure","откровенность"],["sincerity","искренность"],
  ["humor","юмор"],["contradiction","противоречие"],["intrusive_question","лезет в личное"]];
const FEEL_C={warmth:"#ec8362",playful:"#e5b84a",irritation:"#e05a5a",anxiety:"#a78bfa",trust_pos:"#5ad08a",trust_neg:"#7b8794"};
const bar=(v,bad)=>`<span class="adm-bar"><i style="width:${Math.round(Math.max(0,Math.min(1,+v||0))*100)}%;${bad?"background:var(--bad)":""}"></i></span>`;
const kv=(k,v)=>`<div class="adm-kv"><span>${e(k)}</span><div>${v}</div></div>`;
const pre=x=>`<pre class="console" style="max-height:340px">${e(typeof x==="string"?x:JSON.stringify(x,null,1))}</pre>`;
function admChart(rows){                        // feelings (and trust) over the turns, oldest left
  const r=rows.slice().reverse(), W=760, H=120, n=r.length; if(n<2) return "";
  const x=i=>8+i*(W-16)/(n-1), y=v=>H-6-(Math.max(0,Math.min(1,v))*(H-12));
  const line=(get,c,dash)=>{ const pts=r.map((t,i)=>[i,get(t)]).filter(p=>p[1]!=null); if(pts.length<2) return "";
    return `<polyline fill="none" stroke="${c}" stroke-width="1.8" ${dash?'stroke-dasharray="4 3"':""} points="${pts.map(([i,v])=>x(i).toFixed(1)+","+y(v).toFixed(1)).join(" ")}"/>`; };
  const has=r.some(t=>t.state);
  return `<div class="card" style="margin-top:12px"><label class="t">Чувства по ходам</label>
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block">
      ${[0.25,0.5,0.75].map(g=>`<line x1="0" x2="${W}" y1="${y(g)}" y2="${y(g)}" stroke="var(--line)" stroke-width="1"/>`).join("")}
      ${has?Object.entries(FEEL_C).map(([k,c])=>line(t=>t.state?t.state[k]:null,c)).join(""):""}
      ${line(t=>t.verdict&&t.verdict.trust!=null?t.verdict.trust:null,"var(--ink)",true)}</svg>
    <div class="chips" style="margin-top:6px">${has?FEEL.map(([k,n])=>`<span class="tv-chip"><b style="color:${FEEL_C[k]}">●</b> ${n}</span>`).join(""):""}<span class="tv-chip">┄ доверие (итог)</span></div>
    ${has?"":'<div class="hint" style="margin-top:4px">Чувства пишутся в журнал с этой версии ядра: у старых ходов есть только доверие.</div>'}</div>`;
}
function admTurn(t, prev){
  const v=t.verdict||{}, s=t.sensor||{}, u=t.usage||{}, hardErr=(t.validator||[]).filter(x=>!x.startsWith("~"));
  const mem=(t.ev2&&t.ev2.length)?t.ev2:null, open=admOpen.has(t.i);
  const head=`<div class="adm-h"><b>#${t.i+1}</b><span class="hint">${e(when(t.t))}</span>
    <span class="tv-chip m">${e(v.mode||"—")}</span>${v.mask?'<span class="tv-chip">маска</span>':""}${t.swiped?'<span class="tv-chip">свайпнут</span>':""}
    ${v.trust!=null?`<span class="tv-chip">доверие ${(+v.trust).toFixed(2)}</span>`:""}${mem?`<span class="tv-chip">память ${mem.length}</span>`:""}
    ${t.tries>1?`<span class="tv-chip" style="color:var(--warn)">попыток ${t.tries}</span>`:""}${hardErr.length?`<span class="tv-chip" style="color:var(--bad)">ошибок ${hardErr.length}</span>`:""}
    <span class="hint" style="margin-left:auto">${t.ms?(t.ms.total/1000).toFixed(1)+" с":""}${u.total_tokens?" · "+u.total_tokens+" ток.":""}</span></div>
    <div class="adm-u">${e((t.user_msg||"").slice(0,220))}</div>`;
  if(!open) return `<div class="card adm-t" data-i="${t.i}">${head}</div>`;
  const dF=k=>{ if(!prev||!prev.state||!t.state) return ""; const d=t.state[k]-prev.state[k]; return Math.abs(d)<0.005?"":`<span style="color:${d>0?"var(--ok)":"var(--bad)"}">${d>0?"+":""}${d.toFixed(2)}</span>`; };
  const skip=new Set(["mode","mode_ru","mask","mask_form","disclosure","trust","noticed","body","length","n_msgs","why"]);
  return `<div class="card adm-t on" data-i="${t.i}">${head}
   <div class="adm-grid">
    <section><label class="t">Ответ</label><div class="adm-reply">${rp(t.reply||"")}</div></section>
    <section><label class="t">Датчик: что он увидел</label>
      ${s.observations?`<div class="hint" style="margin-bottom:6px">${e(s.observations)}</div>`:""}
      ${SENS.map(([k,n])=>s[k]!=null?kv(n,bar(s[k],["insult","pressure","contradiction","intrusive_question"].includes(k))+` <span class="hint">${(+s[k]).toFixed(2)}</span>`):"").join("")}
      ${kv("тип хода",e(s.action_type||"—")+(s.request_type&&s.request_type!=="none"?" · просьба: "+e(s.request_type):""))}
      ${s.her_question?kv("её вопрос",e(s.her_question)+` → ${s.ignored_question>=0.5?'<b style="color:var(--bad)">проигнорирован</b>':"ответил"} <span class="hint">${(+s.ignored_question).toFixed(1)}</span>`):""}
      ${s.boundary_violation?kv("граница","<b style='color:var(--bad)'>нарушена</b>"):""}${s.contradicts?kv("противоречит",e(s.contradicts)):""}
      ${(s.new_facts||[]).length?kv("новые факты",s.new_facts.map(e).join("<br>")):""}</section>
    <section><label class="t">Решение ядра</label>
      ${kv("режим",`<b>${e(v.mode)}</b><div class="hint">${e(v.mode_ru||"")}</div>`)}
      ${kv("раскрытие",e(v.disclosure||"—"))}
      ${v.mask?kv("маска",e(v.mask_form||"да")):""}
      ${kv("форма",e([v.length,v.n_msgs?v.n_msgs+" сообщ.":""].filter(Boolean).join(" · ")))}
      ${(v.noticed||[]).length?kv("заметила",v.noticed.map(e).join("<br>")):""}
      ${(v.why||[]).length?kv("почему",v.why.map(e).join("<br>")):""}
      ${v.body?kv("тело",BODY.map(([k,n])=>v.body[k]!=null?`${n} ${Math.round(v.body[k]*100)}%`:"").filter(Boolean).join(" · ")):""}
      ${Object.entries(v).filter(([k,x])=>!skip.has(k)&&x!=null&&x!==false&&x!=="").map(([k,x])=>kv(k,e(typeof x==="object"?JSON.stringify(x):x))).join("")}</section>
    ${t.state?`<section><label class="t">Чувства после хода</label>${FEEL.map(([k,n])=>kv(n,bar(t.state[k],k==="irritation"||k==="trust_neg")+` <span class="hint">${(+t.state[k]).toFixed(2)}</span> ${dF(k)}`)).join("")}</section>`:""}
    ${t.feedback&&Object.keys(t.feedback).length?`<section><label class="t">Её самоотчёт → следующий ход</label>
      ${FEEL.filter(([k])=>t.feedback[k]!=null).map(([k,n])=>kv(n,bar(t.feedback[k],k==="irritation")+` <span class="hint">${(+t.feedback[k]).toFixed(2)}</span>`)).join("")}
      ${t.feedback.asked?kv("спросила",e(t.feedback.asked)):""}${t.feedback.promised?kv("пообещала",e(t.feedback.promised)):""}
      <div class="hint" style="margin-top:4px">Чувства подтянутся к этому на 40% перед следующим ходом.</div></section>`:""}
    ${mem?`<section class="wide"><label class="t">Память ev2${t.ms&&t.ms.memory?` · ${(t.ms.memory/1000).toFixed(1)} с`:""}</label>
      <table class="adm-tab"><tr><th>запрос</th><th>итог</th><th>где в дереве</th><th>z / A</th></tr>
      ${mem.map(m=>`<tr><td>${e(m.q||m.claim||"")}${m.claim&&m.q?`<div class="hint">утверждение: ${e(m.claim)}</div>`:""}</td>
        <td><span class="tv-chip${m.status==="found"||m.verdict==="yes"?" m":""}">${e([m.status,m.verdict].filter(Boolean).join(" · "))}</span>${m.why?`<div class="hint">${e(m.why)}</div>`:""}</td>
        <td class="hint">${e(m.path||"")}</td><td class="hint">${m.z!=null?(+m.z).toFixed(2):""}${m.A!=null?" / "+(+m.A).toFixed(2):""}</td></tr>`).join("")}</table></section>`:""}
    ${(t.validator||[]).length||(t.rejected||[]).length?`<section class="wide"><label class="t">Проверки ответа</label>
      ${(t.rejected||[]).map((r,i)=>kv("попытка "+(i+1)+" отклонена",r.map(e).join("<br>"))).join("")}
      ${(t.validator||[]).length?kv("итог",t.validator.map(x=>`<span style="color:${x.startsWith("~")?"var(--muted)":"var(--bad)"}">${e(x)}</span>`).join("<br>")):""}</section>`:""}
    <section class="wide"><details class="tv-d"><summary>Что ядро сказало голосу</summary>${t.directive?pre(t.directive):'<div class="hint">Не записано (ход до этой версии ядра).</div>'}</details>
      <details class="tv-d"><summary>Токены</summary>${pre(u)}</details>
      <details class="tv-d"><summary>Сырой журнал</summary>${pre(t)}</details></section>
   </div></div>`;
}
async function showAdmin(){
  const box=root.querySelector("#tv-admin");
  let list=[]; try{ list=await J("/api/studio/chats2"); }catch(err){}
  if(!list.length){ box.innerHTML='<div class="card"><div class="hint">Ходов пока нет: здесь появится каждый ход ядра после первого сообщения в чате.</div></div>'+admConsole(); admLog(box); return; }
  if(!list.some(c=>c.id===admChat)) admChat=(chat&&list.some(c=>c.id===chat))?chat:list[0].id;
  const rows=await J("/api/studio/turns?id="+encodeURIComponent(admChat));
  if(admFirst&&rows[0]){ admOpen.add(rows[0].i); admFirst=false; }
  const live=rows.filter(t=>!t.swiped), tok=rows.reduce((a,t)=>a+((t.usage||{}).total_tokens||0),0);
  const ms=rows.filter(t=>t.ms).map(t=>t.ms.total), avg=ms.length?ms.reduce((a,b)=>a+b,0)/ms.length/1000:0;
  const y=window.scrollY;
  box.innerHTML=`<div class="card stack">
    <div class="row"><select id="aChat" style="flex:1">${list.map(c=>`<option value="${e(c.id)}"${c.id===admChat?" selected":""}>${e(c.name)} · ${c.turns} ход.</option>`).join("")}</select>
      <label class="sw" style="flex:0 0 auto"><input type="checkbox" id="aLive"${admWatch?" checked":""}> следить</label></div>
    <div class="chips"><span class="tv-chip">ходов ${live.length}</span><span class="tv-chip">свайпов ${rows.length-live.length}</span>
      ${avg?`<span class="tv-chip">в среднем ${avg.toFixed(1)} с</span>`:""}<span class="tv-chip">токенов ${tok.toLocaleString("ru")}</span>
      <button class="tv-link" id="aAll">${admOpen.size?"свернуть все":"развернуть последний"}</button></div></div>
    ${admChart(live)}
    <div class="adm-list">${rows.map((t,k)=>admTurn(t, rows.slice(k+1).find(x=>!x.swiped&&x.state))).join("")}</div>${admConsole()}`;
  window.scrollTo(0,y);
  box.querySelector("#aChat").onchange=ev=>{ admChat=ev.target.value; admOpen.clear(); admFirst=true; showAdmin(); };
  box.querySelector("#aLive").onchange=ev=>{ clearInterval(admWatch); admWatch=ev.target.checked?setInterval(()=>{ if(section==="admin"&&!document.hidden) showAdmin(); },4000):null; };
  box.querySelector("#aAll").onclick=()=>{ if(admOpen.size) admOpen.clear(); else if(rows[0]) admOpen.add(rows[0].i); showAdmin(); };
  box.querySelectorAll(".adm-t .adm-h, .adm-t .adm-u").forEach(h=>h.onclick=()=>{ const i=+h.closest(".adm-t").dataset.i; admOpen[admOpen.has(i)?"delete":"add"](i); showAdmin(); });
  admLog(box);
}
const admConsole=()=>`<details class="tv-d card" id="aCon" style="margin-top:12px"${admConOpen?" open":""}><summary>Консоль ядра</summary><pre class="console" id="aLog"></pre></details>`;
let admConOpen=false;
function admLog(box){ const d=box.querySelector("#aCon"); const fill=async()=>{ const l=await J("/api/studio/log"); const p=box.querySelector("#aLog"); p.textContent=l.join("\n")||"(пусто)"; p.scrollTop=p.scrollHeight; };
  d.ontoggle=()=>{ admConOpen=d.open; if(d.open) fill(); }; if(d.open) fill(); }

/* ---------------- characters (core profiles) ---------------- */
let REL=null;
const ZONES=[-10, -8, -7, -6, -5, -4, -3, 0, 1, 2, 3, 3.5, 4, 5, 5.5, 6, 7, 8, 9, 10, 11, 12];
const tzLabel=z=>"UTC"+(z>=0?"+":"−")+String(Math.abs(z)).replace(".5",":30");
let PL=null;                                   // players + this PC's zone, for "same as mine"
const myTz=()=>{ const me=PL&&PL.players.find(x=>x.id===PL.active); return +((me&&me.tz)??(PL?PL.pc_utc:0)); };
const clockAt=z=>new Date(Date.now()+(+z)*3600e3).toISOString().slice(11,16);
const tzChar=p=>p.tz_char??(p.pc_utc+(+p.tz_shift_h||0));
const tzOpts=cur=>{ const zs=ZONES.includes(+cur)?ZONES:[...ZONES,+cur].sort((a,b)=>a-b);
  return zs.map(z=>`<option value="${z}"${z===+cur?" selected":""}>${tzLabel(z)}</option>`).join(""); };
async function showChars(){
  const box=root.querySelector("#tv-chars");
  if(!REL) REL=await J("/api/studio/relations");
  PL=await J("/api/studio/players");
  const list=await J("/api/studio/profiles2");
  box.innerHTML=`<div class="hint" style="margin-bottom:8px">Как ядро видит персонажей: черты характера в числах. Прокси выбирает профиль по имени в карточке.</div>
   <div class="tv-list">${list.filter(p=>p.id!=="default").map(p=>`<div class="card tv-item" data-id="${e(p.id)}"><div class="tv-ava">${e(initial(p.char_name))}</div>
   <div class="b"><div class="n">${e(p.char_name||p.id)}</div><div class="s">${p.auto?"собран из карточки":"ручной"} · ${e((REL[p.relation]||REL.strangers).ru)} · ${e((p.match||[]).join(", "))}</div></div>${p.nsfw?'<span class="tv-chip m tv-18">18+</span>':'<span class="tv-chip">safe</span>'}<span>›</span></div>`).join("")}</div>`;
  box.querySelectorAll(".tv-item").forEach(x=>x.onclick=()=>editProfile(list.find(p=>p.id===x.dataset.id)));
}
function editProfile(p){
  const d=p.disclosure||{};
  sheet(p.char_name||p.id, `
    <div class="tv-grid2"><div><label class="t">Имя</label><input id="pN" value="${e(p.char_name)}"></div><div><label class="t">Узнавать по</label><input id="pM" value="${e((p.match||[]).join(", "))}"></div></div>
    <label class="sw" style="margin-top:12px"><input type="checkbox" id="pX"${p.nsfw?" checked":""}> <b>18+</b>&nbsp;— откровенные сцены</label>
    <div class="hint">Включай только для взрослого по карточке персонажа. Откровенное всё равно приходит в своё время: когда ядро открыло близость (доверие и неделя знакомства).</div>
    <div class="tv-field"><span class="hint">Формат игры</span><select id="pFmt">
      <option value="messenger"${p.messenger_style?" selected":""}>Переписка: сообщения в мессенджере (+ строка о том, что она делает)</option>
      <option value="scene"${p.messenger_style?"":" selected"}>Живая сцена: вы рядом, абзацы с *действиями*</option></select></div>
    <div class="tv-field"><span class="hint">Часовые пояса: от её времени зависит, спит она, работает или свободна</span>
      <div class="tv-grid2"><div><span class="hint">Её часовой пояс</span><select id="pTzC">${tzOpts(tzChar(p))}</select></div>
        <div><span class="hint">Твой (Настройки → Игрок)</span><div style="padding:8px 2px">${tzLabel(myTz())}</div></div></div>
      <div class="row" style="margin-top:6px;gap:8px;align-items:center"><button id="pTzSame" style="width:auto">Как у меня</button><span class="hint" id="pTzNow"></span></div></div>
    <h3 style="margin-top:16px"><span>Отношения в начале игры</span></h3>
    <div class="hint">Кто вы друг другу, когда игра начинается. Жене или давней подруге не нужно заслуживать доверие с нуля — но потерять его она может, как любой.${p.relation_quote?` По карточке: «${e(p.relation_quote)}».`:""} Действует на новые игры; в начатой правь «Чувства».</div>
    <div class="tv-field"><select id="pRel">${Object.entries(REL).map(([k,r])=>`<option value="${k}"${k===(p.relation||"strangers")?" selected":""}>${e(r.ru)}</option>`).join("")}</select></div>
    <div class="tv-grid2" style="grid-template-columns:repeat(3,1fr)"><div><span class="hint">Знакомы, дней</span><input id="pDays" type="number" min="0" max="36500"></div>
      <div><span class="hint">Доверие</span><input id="pTr" type="number" step="0.05" min="0" max="0.95"></div>
      <div><span class="hint">Тепло</span><input id="pWa" type="number" step="0.05" min="0" max="0.95"></div></div>
    <h3 style="margin-top:16px"><span>Характер</span></h3>
    ${GENES.map(([k,n,h])=>`<div class="tv-slider"><span>${n}</span><input type="range" min="0" max="1" step="0.05" value="${p.genome[k]??0.5}" data-g="${k}"><span class="v">${(+(p.genome[k]??0.5)).toFixed(2)}</span><small>${h}</small></div>`).join("")}
    <h3 style="margin-top:16px"><span>Что и когда рассказывает о себе</span></h3>
    <div class="tv-field"><label class="t">Легко</label><input id="dL" value="${e(d.light)}"></div>
    <div class="tv-field"><label class="t">Личное (при доверии)</label><input id="dP" value="${e(d.personal)}"></div>
    <div class="tv-field"><label class="t">Глубокое (при большом доверии)</label><input id="dD" value="${e(d.deep)}"></div>
    <div class="tv-field"><label class="t">Канон (факты, которым нельзя противоречить)</label><textarea id="pC">${e(p.canon)}</textarea></div>
    <button class="primary" style="margin-top:12px" id="pS">Сохранить</button><p class="hint">Действует со следующего хода, перезапуск не нужен.</p>`,
    (el,close)=>{ el.querySelectorAll("input[type=range]").forEach(i=>i.oninput=()=>i.nextElementSibling.textContent=(+i.value).toFixed(2));
      const fill=st=>{ el.querySelector("#pDays").value=st.days; el.querySelector("#pTr").value=st.trust; el.querySelector("#pWa").value=st.warmth; };
      fill(Object.assign({}, REL[p.relation||"strangers"]||REL.strangers, p.start||{}));
      el.querySelector("#pRel").onchange=ev=>fill(REL[ev.target.value]);
      const tzNow=()=>{ el.querySelector("#pTzNow").textContent=`сейчас у тебя ${clockAt(myTz())}, у неё ${clockAt(el.querySelector("#pTzC").value)}`; };
      el.querySelector("#pTzC").onchange=tzNow; tzNow();
      el.querySelector("#pTzSame").onclick=()=>{ el.querySelector("#pTzC").value=String(myTz()); tzNow(); };
      el.querySelector("#pS").onclick=async()=>{ const genome={}; el.querySelectorAll("[data-g]").forEach(i=>genome[i.dataset.g]=+i.value);
        const rel=el.querySelector("#pRel").value;
        await P("/api/studio/profile_save",{id:p.id,nsfw:el.querySelector("#pX").checked,relation:rel,format:el.querySelector("#pFmt").value,tz_char:+el.querySelector("#pTzC").value,
          start:{days:+el.querySelector("#pDays").value,trust:+el.querySelector("#pTr").value,warmth:+el.querySelector("#pWa").value,playful:(REL[rel]||REL.strangers).playful},char_name:el.querySelector("#pN").value,match:el.querySelector("#pM").value.split(","),genome,
          canon:el.querySelector("#pC").value,disclosure:{light:el.querySelector("#dL").value,personal:el.querySelector("#dP").value,deep:el.querySelector("#dD").value}});
        toast("Профиль сохранён"); close(); showChars(); }; });
}

/* ---------------- creator ---------------- */
const GENRES=["повседневность","романтика","драма","комедия","мелодрама","приключения","фэнтези","тёмное фэнтези","научная фантастика",
  "киберпанк","постапокалипсис","мистика","хоррор","триллер","детектив","нуар","криминал","историческое","психологическое","офис и работа","курорт и путешествие"];
const TROPES=["медленное сближение","от вражды к симпатии","соседи","коллеги","бывшие","второй шанс","фиктивные отношения","вынужденно вместе",
  "запретное","тайна прошлого","спасение","соперники","телохранитель","наставник и ученик","разные миры","случайная встреча","старые друзья",
  "любовный треугольник","курортный роман","переписка с незнакомцем"];
const TRAITS=["тёплая","колючая","застенчивая","дерзкая","холодная","игривая","меланхоличная","властная","заботливая","загадочная",
  "циничная","мечтательная","вспыльчивая","рассудительная","ранимая","самоуверенная","упрямая","язвительная","нежная","замкнутая"];
const SPEECH=["прямая","ироничная","немногословная","болтливая","мягкая","грубоватая","книжная","с юмором","с матом","формальная"];
let creating=null;
const mrow=ph=>`<div class="tv-mrow"><input placeholder="${e(ph)}"><button class="icon" data-rm title="Убрать">✕</button></div>`;
const multi=(id,label,ph,hint)=>`<div class="tv-multi" id="${id}" data-ph="${e(ph)}"><label class="t">${label} <span class="tv-cnt hint">${hint}</span></label>
  <div class="rows">${mrow(ph)}</div><button class="tv-add" data-add>+ ещё</button></div>`;
const pick=(id,list,max,on=[])=>`<div class="chips" id="${id}" data-max="${max}">${list.map(t=>`<span class="chip${on.includes(t)?" on":""}" data-v="${e(t)}">${e(t)}</span>`).join("")}</div>`;
async function showCreate(){
  const box=root.querySelector("#tv-create");
  if(creating) return showCreated(creating);
  let list=[]; try{ list=await J("/api/studio/chars"); }catch(err){}
  if(!PL) PL=await J("/api/studio/players");
  if(!REL) REL=await J("/api/studio/relations");
  const inp=(id,ph)=>`<input id="${id}" placeholder="${e(ph)}">`;
  box.innerHTML=`
  <div class="card stack">
    <label class="t">Идея и завязка</label>
    <textarea id="cIdea" style="min-height:120px" placeholder="Соседка по лестничной клетке, японка-фотограф, ночами снимает город. Колючая с незнакомцами, слабость — уличные кошки. Встреча: я помогаю ей поймать сбежавшего кота."></textarea>
    <div class="tv-grid2"><div><label class="t">Имя</label>${inp("cName","придумает сам")}</div>
      <div><label class="t">Формат</label><select id="cFmt"><option value="scene">живая сцена</option><option value="messenger">переписка</option></select></div></div>
  </div>

  <div class="card tv-sec"><h4>Жанр и сюжет</h4><div class="hint">Всё ниже необязательно: пустое модель решит сама.</div>
    <label class="t">Жанр <span class="tv-cnt hint">до 3</span></label>${pick("cGenre",GENRES,3,["повседневность"])}
    <div class="sub"><label class="t">Тропы и динамика <span class="tv-cnt hint">до 3</span></label>${pick("cTrope",TROPES,3)}</div>
    <div class="sub"><label class="t">Мир и место</label>${inp("cWorld","Токио наших дней · портовый город в стимпанке · станция на орбите")}</div>
    <div class="sub"><label class="t">Рейтинг</label><span class="tv-mini" id="cNsfw"><button data-v="0" class="on">без 18+</button><button data-v="1">18+</button></span>
      <div class="hint" style="margin-top:6px">18+ не значит «сразу»: близость ядро открывает, когда доверие и время знакомства позволяют.</div></div>
  </div>

  <div class="card tv-sec"><h4>Кто она</h4><div class="hint">Характер и голос. Ядро держит их весь разговор.</div>
    <div class="tv-grid2"><div><label class="t">Возраст</label><input id="cAge" type="number" min="20" max="90" placeholder="20+"></div>
      <div><label class="t">Занятие, роль</label>${inp("cRole","фотограф, бариста, наёмница…")}</div></div>
    <div class="sub"><label class="t">Темперамент <span class="tv-cnt hint">до 3</span></label>${pick("cTrait",TRAITS,3)}</div>
    <div class="sub"><label class="t">Манера речи <span class="tv-cnt hint">до 2</span></label>${pick("cSpeech",SPEECH,2)}</div>
  </div>

  <div class="card tv-sec"><h4>Глубина</h4><div class="hint">То, что делает её живой: мотивы, раны, тайны. Секреты она откроет не сразу, а по мере доверия.</div>
    <div class="stack">
      ${multi("cWants","Чего хочет","накопить на свою выставку","цели, мечты")}
      ${multi("cFears","Страхи и раны","что её снова бросят без объяснений","что болит из прошлого")}
      ${multi("cSecret","Секреты","до сих пор хранит ключи от квартиры бывшего","от лёгкого к глубокому")}
      ${multi("cLimits","Границы","не терпит вранья","чего не потерпит")}
    </div>
  </div>

  <div class="card tv-sec"><h4>Для ядра</h4><div class="hint">С чего начинаются чувства и как она реагирует. Потом всё можно поправить в «Персонажах».</div>
    <div class="tv-grid2"><div><label class="t">Кто вы в начале</label><select id="cRel">${Object.entries(REL).map(([k,r])=>`<option value="${k}">${e(r.ru)}</option>`).join("")}</select></div>
      <div><label class="t">Её часовой пояс</label><div class="row" style="gap:6px"><select id="cTz" style="flex:1">${tzOpts(myTz())}</select><button id="cTzSame" title="Как у меня">=</button></div></div></div>
    <div class="hint" id="cTzNow" style="margin-top:6px"></div>
    <details class="tv-d"><summary>Черты характера · авто</summary><div class="hint" style="margin:6px 0 4px">«Авто» — прочитает из карточки. Иначе ядро возьмёт твоё значение.</div>
      ${GENES.map(([k,n,h])=>`<div class="tv-gene"><span>${n}<small>${h}</small></span>${mini("g\" data-g=\""+k,[["low","меньше"],["","авто"],["high","больше"]],"")}</div>`).join("")}</details>
  </div>

  <div class="tv-go"><div class="card"><span class="hint" id="cGoH">Карточка, лорбук, пресет и профиль ядра · 2–3 мин</span><button class="primary" id="cGo">Создать</button></div></div>

  ${list.length?`<h3 style="margin:26px 0 10px;font-size:15px">Созданные</h3><div class="tv-list">${list.map(c=>`<div class="card tv-item" data-id="${e(c.id)}">
    <div class="tv-ava">${e(initial(c.name))}</div><div class="b"><div class="n">${e(c.name)}</div><div class="s">${e(c.notes)}</div></div>${c.core_profile?'<span class="tv-chip">ядро ✓</span>':""}<span>›</span></div>`).join("")}</div>`:""}`;
  const q=s=>box.querySelector(s);
  const cNow=()=>q("#cTzNow").textContent=`у неё сейчас будет ${clockAt(q("#cTz").value)} (у тебя ${clockAt(myTz())}) — от этого зависит, спит она или занята`;
  q("#cTz").onchange=cNow; cNow();
  q("#cTzSame").onclick=()=>{ q("#cTz").value=String(myTz()); cNow(); };
  box.querySelectorAll(".chips[data-max]").forEach(g=>g.querySelectorAll(".chip").forEach(c=>c.onclick=()=>{
    if(!c.classList.contains("on")){ const on=g.querySelectorAll(".chip.on"); if(on.length>=+g.dataset.max) on[0].classList.remove("on"); }
    c.classList.toggle("on"); }));
  box.querySelectorAll(".tv-mini").forEach(m=>m.querySelectorAll("button").forEach(b=>b.onclick=()=>{
    m.querySelectorAll("button").forEach(x=>x.classList.toggle("on",x===b));
    const n=box.querySelectorAll(".tv-mini.g button.on:not([data-v=''])").length;
    q("details.tv-d summary").textContent="Черты характера · "+(n?"задано "+n:"авто"); }));
  box.querySelectorAll(".tv-item").forEach(x=>x.onclick=async()=>{ creating=await J("/api/studio/char?id="+encodeURIComponent(x.dataset.id)); showCreated(creating); });
  const addRow=m=>{ m.querySelector(".rows").insertAdjacentHTML("beforeend",mrow("ещё один пункт")); wire(m); m.querySelector(".rows .tv-mrow:last-child input").focus(); };
  const wire=m=>m.querySelectorAll(".tv-mrow").forEach(r=>{ r.querySelector("input").onkeydown=ev=>{ if(ev.key==="Enter"){ ev.preventDefault(); addRow(m); } };
    r.querySelector("[data-rm]").onclick=()=>{ if(m.querySelectorAll(".tv-mrow").length>1) r.remove(); else r.querySelector("input").value=""; }; });
  box.querySelectorAll(".tv-multi").forEach(m=>{ wire(m); m.querySelector("[data-add]").onclick=()=>addRow(m); });
  const many=id=>[...box.querySelectorAll(`#${id} input`)].map(i=>i.value.trim()).filter(Boolean);
  const chosen=id=>[...box.querySelectorAll(`#${id} .chip.on`)].map(c=>c.dataset.v);
  const val=id=>q("#"+id).value.trim();
  q("#cGo").onclick=async()=>{ const idea=val("cIdea"); if(!idea){ q("#cIdea").focus(); return toast("Опиши идею"); }
    const genes={}; box.querySelectorAll(".tv-mini.g").forEach(m=>{ const v=m.querySelector(".on").dataset.v; if(v) genes[m.dataset.g]=v; });
    const opts={genres:chosen("cGenre"),tropes:chosen("cTrope"),traits:chosen("cTrait"),speech:chosen("cSpeech"),
      world:val("cWorld"),age:val("cAge"),role:val("cRole"),wants:many("cWants"),fears:many("cFears"),secret:many("cSecret"),limits:many("cLimits"),
      nsfw:q("#cNsfw .on").dataset.v==="1",relation:q("#cRel").value,genes,format:q("#cFmt").value,name:val("cName"),tz:+q("#cTz").value};
    const b=q("#cGo"), h=q("#cGoH"); b.disabled=true; b.textContent="Создаю…"; h.textContent="Пишу карточку и лорбук… (пара минут)";
    try{ creating=await P("/api/studio/char_generate",{idea,opts});
      h.textContent="Собираю профиль ядра… (~30 с)";
      try{ await P("/api/studio/char_core",{id:creating.id}); creating=await J("/api/studio/char?id="+encodeURIComponent(creating.id)); }
      catch(err){ toast("Карточка готова, профиль ядра — нет: "+err.message); }
      showCreated(creating); window.scrollTo(0,0);
      if(document.hidden&&window.Notification&&Notification.permission==="granted") new Notification("Персонаж готов",{body:creating.name}); }
    catch(err){ toast(err.message); b.disabled=false; b.textContent="Создать"; h.textContent="Не получилось — попробуй ещё раз"; } };
}
const CF=[["description","Внешность и биография",180],["personality","Характер",140],["scenario","Завязка",90],["first_mes","Приветствие",140],
  ["mes_example","Примеры речи",140],["secrets","Секреты",70],["creator_notes","Заметка для игрока",50]];
function showCreated(c){
  const box=root.querySelector("#tv-create");
  const pre=c.preset||{};
  box.innerHTML=`<div class="tv-head"><button class="icon" id="cBack">←</button><h2>${e(c.name)}</h2></div>
   <div class="card">
     <div class="stack">
       <button class="primary" id="cPlay">▶ Начать игру</button>
       <button id="cCore">${c.core_profile?"Профиль ядра есть ✓ — пересобрать":"Сделать профиль ядра"}</button></div></div>
   <div class="hint" style="margin:8px 2px">Правки ниже сохраняются кнопкой внизу. Профиль ядра — её характер и чувства: без него ядро возьмёт общий.</div>
   <div class="card">${CF.map(([k,n,h])=>`<details class="tv-d"${k==="first_mes"?" open":""}><summary>${n}</summary><textarea data-k="${k}" style="min-height:${h}px;margin-top:8px">${e(c[k])}</textarea></details>`).join("")}
     <details class="tv-d"><summary>Лорбук (${(c.lorebook||[]).length})</summary>${(c.lorebook||[]).map((l,i)=>`<div class="tv-field"><input data-l="${i}" data-f="name" value="${e(l.name)}">
       <input data-l="${i}" data-f="keys" value="${e((l.keys||[]).join(", "))}" style="margin-top:4px"><textarea data-l="${i}" data-f="content" style="margin-top:4px;min-height:70px">${e(l.content)}</textarea></div>`).join("")}</details>
     <details class="tv-d"><summary>Пресет</summary>${["main","style","tone"].map(k=>`<div class="tv-field"><label class="t">${{main:"Основной",style:"Стиль",tone:"Тон"}[k]}</label><textarea data-p="${k}">${e(pre[k])}</textarea></div>`).join("")}</details>
     <button class="primary" style="margin-top:12px" id="cSave">Сохранить правки</button></div>`;
  box.querySelector("#cBack").onclick=()=>{ creating=null; showCreate(); };
  const collect=()=>{ const d={id:c.id}; box.querySelectorAll("[data-k]").forEach(t=>d[t.dataset.k]=t.value);
    d.lorebook=(c.lorebook||[]).map((l,i)=>({name:box.querySelector(`[data-l="${i}"][data-f=name]`).value,keys:box.querySelector(`[data-l="${i}"][data-f=keys]`).value.split(",").map(s=>s.trim()).filter(Boolean),content:box.querySelector(`[data-l="${i}"][data-f=content]`).value}));
    d.preset={}; box.querySelectorAll("[data-p]").forEach(t=>d.preset[t.dataset.p]=t.value); return d; };
  box.querySelector("#cSave").onclick=async()=>{ creating=await P("/api/studio/char_save",collect()); toast("Сохранено"); };
  box.querySelector("#cPlay").onclick=async()=>{ try{ creating=await P("/api/studio/char_save",collect()); }catch(err){}   // play what is on screen
    if(window.CHATAPP) CHATAPP.startGame(c.id); };
  box.querySelector("#cCore").onclick=async()=>{ const b=box.querySelector("#cCore"); b.disabled=true; b.textContent="Собираю профиль ядра… (~30 с)";
    try{ await P("/api/studio/char_save",collect()); const r=await P("/api/studio/char_core",{id:c.id}); toast("Профиль ядра: "+r.profile);
      creating=await J("/api/studio/char?id="+encodeURIComponent(c.id)); showCreated(creating); }catch(err){ toast(err.message); b.disabled=false; } };
}

/* ---------------- players ---------------- */
async function renderPlayers(el){
  const pl=await J("/api/studio/players"); PL=pl;
  el.innerHTML=`<label class="t">Игрок</label>
    <div class="hint">Кем ты играешь. Новые игры начинаются с выбранным профилем; у уже начатой игры свой — он меняется кнопкой «Игрок» в самой игре.</div>
    <div>${pl.players.map(x=>`<div class="tv-pl" data-id="${e(x.id)}"><div class="tv-ava">${e(initial(x.name))}</div><div><b>${e(x.name)}</b>${x.id===pl.active?' <span class="tv-chip m">выбран</span>':""}<small>${e(x.about||"без описания")}</small></div></div>`).join("")}</div>
    <button id="plNew">+ Новый профиль</button>`;
  const edit=x=>sheet(x.id?"Профиль игрока":"Новый профиль", `
    <div class="tv-field"><span class="hint">Имя в играх</span><input id="plN" value="${e(x.name||"")}"></div>
    <div class="tv-field"><span class="hint">Особенности: кто он, как выглядит, как держится. Персонаж видит это как данность с первого хода</span>
      <textarea id="plA" style="min-height:120px" placeholder="Высокий, спокойный, говорит негромко. Программист, недавно переехал...">${e(x.about||"")}</textarea></div>
    <div class="tv-field"><span class="hint">Твой часовой пояс (по нему кнопка «Как у меня» у персонажей)</span><select id="plTz">${tzOpts(x.tz??pl.pc_utc)}</select></div>
    <div class="actions"><button class="primary" id="plS">Сохранить</button></div>
    ${x.id?`<div class="actions" style="margin-top:8px">${x.id!==pl.active?'<button id="plUse">Играть этим профилем</button>':""}${pl.players.length>1?'<button id="plD" style="color:var(--bad)">Удалить</button>':""}</div>`:""}`,
    (sh,close)=>{ const done=()=>{ close(); renderPlayers(el); };
      sh.querySelector("#plS").onclick=async()=>{ await P("/api/studio/player_save",{id:x.id||"",name:sh.querySelector("#plN").value,about:sh.querySelector("#plA").value,look:x.look||"",tz:+sh.querySelector("#plTz").value}); toast("Сохранено"); done(); };
      const u=sh.querySelector("#plUse"); if(u) u.onclick=async()=>{ await P("/api/studio/player_active",{id:x.id}); done(); };
      const d=sh.querySelector("#plD"); if(d) d.onclick=async()=>{ if(confirm("Удалить профиль «"+x.name+"»?")){ await P("/api/studio/player_delete",{id:x.id}); done(); } }; });
  el.querySelectorAll(".tv-pl").forEach(r=>r.onclick=()=>edit(pl.players.find(x=>x.id===r.dataset.id)));
  el.querySelector("#plNew").onclick=()=>edit({});
}

/* ---------------- settings ---------------- */
async function showSettings(){
  const box=root.querySelector("#tv-settings");
  if(!px) await proxyRefresh();
  const c=px.config;
  box.innerHTML=`<div class="card stack" id="sPlayers"></div>
  <div class="card stack" style="margin-top:12px">
    <label class="t">Игра</label>
    <label class="sw"><input type="checkbox" id="sAuto"${c.auto_profiles?" checked":""}> Собирать профиль ядра из незнакомой карточки</label>
    <div class="tv-grid2"><div><span class="hint" title="DeepSeek в режиме размышления (включён по умолчанию) температуру не использует">Креативность голоса (только без размышления)</span><input id="sTemp" type="number" step="0.05" min="0" max="1.5" value="${c.temperature}"></div>
      <div><span class="hint">Макс. длина ответа, токенов</span><input id="sTok" type="number" step="100" min="100" max="4000" value="${c.max_tokens}"></div></div>
    <div><span class="hint">Пауза между сообщениями считается максимум, часов</span><input id="sGap" type="number" min="1" max="720" value="${c.max_gap_h}"></div>
    <button class="primary" id="sSave">Сохранить и перезапустить ядро</button></div>
  <div class="card stack" style="margin-top:12px" id="sModel"><label class="t">Модель</label>
    <div class="row"><div style="flex:1">${e(px.provider||"")} · <b>${e(px.voice||"")}</b>${px.key_ok?"":' · <span style="color:var(--bad)">нет ключа</span>'}</div><button id="sModelGo">Изменить</button></div></div>
  <details class="tv-d card" style="margin-top:12px"><summary>Консоль ядра</summary><pre class="console" id="sLog"></pre></details>`;
  renderPlayers(box.querySelector("#sPlayers"));
  box.querySelector("#sModelGo").onclick=()=>go("model");
  if(!root.querySelector('#tvSeg [data-s="model"]')) box.querySelector("#sModel").remove();   // the phone: no «Модель»
  box.querySelector("#sSave").onclick=async()=>{ await P("/api/studio/config",{auto_profiles:box.querySelector("#sAuto").checked,
      temperature:+box.querySelector("#sTemp").value,max_tokens:+box.querySelector("#sTok").value,max_gap_h:+box.querySelector("#sGap").value});
    if(px.owned){ await P("/api/studio/restart"); toast("Сохранено, ядро перезапущено"); } else toast("Сохранено"); setTimeout(proxyRefresh,1200); };
  box.querySelector("details").ontoggle=async()=>{ const l=await J("/api/studio/log"); box.querySelector("#sLog").textContent=l.join("\n")||"(пусто)"; };
}

/* ---------------- model: provider, model and key of her voice (this PC only) ---------------- */
let MC=null;                                         // what /api/studio/model said: {provider, model, base_url, has_key, key_hint, providers}
async function showModel(){
  const box=root.querySelector("#tv-model");
  try{ MC=await J("/api/studio/model"); }catch(err){ box.innerHTML=`<div class="tv-empty">${e(err.message)}</div>`; return; }
  let cur=MC.provider;
  const prov=id=>MC.providers.find(p=>p.id===id)||MC.providers[0];
  const render=()=>{
    const p=prov(cur), same=cur===MC.provider;
    box.innerHTML=`<div class="card stack">
      ${!MC.has_key?`<div class="hint" style="color:var(--warn)">Чтобы персонажи отвечали, нужен ключ модели. Выбери провайдера и вставь ключ.</div>`:""}
      <label class="t">Провайдер</label>
      <select id="mP">${MC.providers.map(x=>`<option value="${e(x.id)}"${x.id===cur?" selected":""}>${e(x.name)}</option>`).join("")}</select>
      ${cur==="custom"?`<div><span class="hint">Адрес (OpenAI-совместимый, обычно кончается на /v1)</span><input id="mU" placeholder="http://127.0.0.1:8000/v1" value="${e(same?MC.base_url:"")}"></div>`:""}
      <div><span class="hint">Модель</span><input id="mM" placeholder="${e(p.model||"имя модели")}" value="${e(same&&MC.model!==p.model?MC.model:"")}"></div>
      ${p.key?`<div><span class="hint">Ключ API${p.site?` — взять: <a href="${e(p.site)}" target="_blank" rel="noopener">${e(p.site.replace(/^https?:\/\//,""))}</a>`:""}</span>
        <input id="mK" type="password" autocomplete="off" placeholder="${same&&MC.key_hint?"сохранён: "+e(MC.key_hint)+" — оставь пустым, чтобы не менять":"вставь ключ"}"></div>`
        :`<div class="hint">Ключ не нужен: Ollama работает на этом ПК. Модель должна быть скачана (<code>ollama pull ${e(p.model)}</code>).</div>`}
      <div class="hint" id="mRes"></div>
      <div class="tv-grid2"><button id="mT">Проверить</button><button class="primary" id="mS">Сохранить</button></div>
      <div class="hint">Ключ хранится в файле <code>.env</code> на этом ПК и никуда, кроме выбранного провайдера, не уходит. С телефона этот экран недоступен.</div></div>`;
    const val=()=>({provider:cur, model:box.querySelector("#mM").value.trim(), key:box.querySelector("#mK")?.value.trim()||"", base_url:box.querySelector("#mU")?.value.trim()||null});
    const res=(ok,t)=>{ const r=box.querySelector("#mRes"); r.style.color=ok?"var(--ok)":"var(--bad)"; r.textContent=t; };
    box.querySelector("#mP").onchange=ev=>{ cur=ev.target.value; render(); };
    box.querySelector("#mT").onclick=async()=>{ const b=box.querySelector("#mT"); b.disabled=true; res(true,"Проверяю…"); box.querySelector("#mRes").style.color="";
      try{ const r=await P("/api/studio/model/test",val()); r.ok?res(true,"✓ Работает"):res(false,"✕ "+r.error); }catch(err){ res(false,"✕ "+err.message); } b.disabled=false; };
    box.querySelector("#mS").onclick=async()=>{ const b=box.querySelector("#mS"); b.disabled=true;
      try{ MC=Object.assign(MC,await P("/api/studio/model",val())); cur=MC.provider; render();
        res(true,"Сохранено, ядро перезапущено"+(MC.restart_error?": "+MC.restart_error:"")); setTimeout(proxyRefresh,1500); }
      catch(err){ res(false,"✕ "+err.message); b.disabled=false; } };
  };
  render();
}

/* ---------------- phone: a QR that pairs the phone (this PC only) ---------------- */
async function showPhone(){
  const box=root.querySelector("#tv-phone");
  const base=localStorage.getItem("thymos_phone_base")||"";
  let d; try{ d=await J("/api/studio/phone?base="+encodeURIComponent(base)); }catch(err){ box.innerHTML=`<div class="tv-empty">${e(err.message)}</div>`; return; }
  const noLan=!d.lan;
  box.innerHTML=`<div class="card stack">
    <label class="t">Открыть на телефоне</label>
    ${noLan?`<div class="hint" style="color:var(--warn)">Этот ПК не в сети: подключи его к Wi-Fi или кабелем к роутеру и обнови страницу.</div>`:""}
    <div class="cx-qr"><div class="cx-code">${window.qrSvg?qrSvg(d.url):""}</div>
      <div class="hint">Наведи камеру телефона на код — откроется чат, и телефон запомнит вход на год.<br><br>
      Телефон должен быть в <b>той же Wi-Fi</b>, что и этот ПК.</div></div>
    <div class="row"><input readonly value="${e(d.url)}" onfocus="this.select()" style="flex:1;min-width:0;font:13px ui-monospace,Consolas,monospace"><button id="phC">Скопировать</button></div>
    <div class="hint">Адрес — это ключ: кто его откроет в вашей сети, тот войдёт. Не пересылай его чужим.</div></div>
  <div class="card stack" style="margin-top:12px"><label class="t">Свой адрес (HTTPS, Tailscale)</label>
    <div class="hint">Открываешь Thymos на телефоне по своему адресу, например через <code>tailscale serve</code>? Впиши его — код выше поведёт туда. Пусто — адрес в домашней сети.</div>
    <div class="row"><input id="phB" value="${e(base)}" placeholder="https://мой-пк.tailnet.ts.net" style="flex:1;min-width:0"><button id="phS">Применить</button></div></div>
  <div class="card stack" style="margin-top:12px"><label class="t">Не открывается?</label>
    <div class="hint">Проверь, что телефон в той же сети (не мобильный интернет, не гостевая Wi-Fi).<br>
    Брандмауэр должен пускать порт ${d.port}:<br>
    Linux с ufw: <code>sudo ufw allow ${d.port}/tcp</code> · с firewalld: <code>sudo firewall-cmd --add-port=${d.port}/tcp --permanent && sudo firewall-cmd --reload</code><br>
    Windows: при первом запуске разреши Python доступ к <b>частной</b> сети (или правило на TCP ${d.port}).<br>
    Наружу, в интернет, порт не открывай.</div></div>
  <div class="card stack" style="margin-top:12px"><label class="t">Доступ</label>
    <div class="hint">Сброс выкидывает все телефоны, которые уже входили: им нужно будет отсканировать новый код.</div>
    <button id="phR">Сбросить доступ</button></div>`;
  box.querySelector("#phC").onclick=ev=>copyText(d.url,ev.target);
  box.querySelector("#phS").onclick=()=>{ localStorage.setItem("thymos_phone_base",box.querySelector("#phB").value.trim()); showPhone(); };
  box.querySelector("#phR").onclick=async()=>{ if(!confirm("Сбросить доступ? Все телефоны выйдут, нужен будет новый QR.")) return;
    try{ await P("/api/studio/phone/reset"); toast("Доступ сброшен: новый код"); showPhone(); }catch(err){ toast(err.message); } };
}

/* ---------------- copy to clipboard (the phone page is plain http: no Clipboard API there) ---------------- */
function copyText(t, btn){
  const done=()=>{ if(btn){ const o=btn.textContent; btn.textContent="✓"; setTimeout(()=>btn.textContent=o,1400); } toast("Скопировано: "+t); };
  if(navigator.clipboard&&window.isSecureContext) return navigator.clipboard.writeText(t).then(done,()=>legacy());
  legacy();
  function legacy(){                                  // http://thymos.local is not a "secure context": no Clipboard API on the phone
    const i=Object.assign(document.createElement("textarea"),{value:t}); i.setAttribute("readonly",""); i.style.cssText="position:fixed;top:0;opacity:0";
    document.body.appendChild(i); i.focus(); i.select(); i.setSelectionRange(0,t.length);
    let ok=false; try{ ok=document.execCommand("copy"); }catch(err){} i.remove();
    ok?done():toast("Не вышло скопировать: зажми поле и выбери «Скопировать»"); }
}

/* ---------------- boot ---------------- */
let started=false;
window.STUDIO={go:s=>go(s), show(){ if(!started){ started=true; setInterval(proxyRefresh,4000); } fromHash(); proxyRefresh(); go(section); }};
// «Модель» (and «Телефон») exist only on this PC: the server answers 403 to the phone
fetch("/api/studio/model").then(r=>{ if(r.status===403) root.querySelectorAll("#tvSeg [data-local]").forEach(b=>b.remove()); }).catch(()=>{});
proxyRefresh();
// deep links: #studio, #studio/create, #studio/chars, #studio/settings, #studio/chat/<id>[/memory|/feel|/look]
function fromHash(){                     // the chat app links here: #studio/chat/app_<id>/feel opens her feelings for that game
  const hp=location.hash.slice(1).split("/");
  if(hp[0]!=="studio") return;
  if(hp[1]==="chat"&&hp[2]){ chat=decodeURIComponent(hp[2]); pendingSheet=hp[3]||null; section="games"; }
  else if(["games","chars","memory","admin","create","settings","model","phone"].includes(hp[1])) section=hp[1]; }
fromHash();
})();
