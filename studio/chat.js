/* Thymos's own chat — the phone app's main screen. A turn is one bubble of blocks: ✦ action (italic strip) and speech.
   Texting games: her messages are separate bubbles, no actions, and she may write first (push). Routes: #chat, #chat/<id>. */
(function(){
const css = `
#page-chat{max-width:820px;margin:0 auto}
body.chat-open header{display:none}
body.chat-open #page-chat{display:flex;flex-direction:column;height:100dvh;padding:0}
.ch-list{padding:12px 14px 90px}
.ch-top{display:flex;align-items:center;gap:8px;margin:2px 0 12px}
.ch-top h2{flex:1;margin:0;font-size:18px}
.ch-item{display:flex;gap:12px;align-items:center;padding:12px;cursor:pointer;margin-bottom:8px}
.ch-item:hover{border-color:var(--accent)}
.ch-ava{width:46px;height:46px;border-radius:50%;background:linear-gradient(135deg,var(--accent),#8b5cf6);display:grid;place-items:center;font-weight:700;color:var(--accent-ink);flex:0 0 auto;overflow:hidden;font-size:18px}
.ch-ava img{width:100%;height:100%;object-fit:cover}
.ch-item .b{flex:1;min-width:0}
.ch-item .n{font-weight:650;display:flex;gap:6px;align-items:center}
.ch-item .s{color:var(--muted);font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ch-item .r{text-align:right;font-size:11.5px;color:var(--muted)}
.ch-badge{display:inline-block;min-width:20px;padding:1px 6px;border-radius:999px;background:var(--accent);color:var(--accent-ink);font-weight:700;font-size:11px;text-align:center;margin-top:4px}
.ch-tag{font-size:10.5px;font-weight:500;color:var(--muted);background:var(--chip);padding:1px 7px;border-radius:999px}
.ch-empty{color:var(--muted);text-align:center;padding:40px 10px}
.ch-bar{display:flex;align-items:center;gap:10px;padding:10px 12px;border-bottom:1px solid var(--line);background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:blur(10px);flex:0 0 auto}
.ch-bar .ch-ava{width:36px;height:36px;font-size:15px}
.ch-bar .who{flex:1;min-width:0}
.ch-bar .who b{display:block;font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ch-bar .who small{color:var(--muted);font-size:11.5px}
.ch-bar button{background:none;border-color:transparent;font-size:18px;padding:4px 8px}
.ch-msgs{flex:1;min-height:0;overflow-y:auto;padding:12px 12px 6px;display:flex;flex-direction:column;gap:8px;overscroll-behavior:contain}
.ch-day{align-self:center;font-size:11px;color:var(--muted);background:var(--chip);padding:2px 10px;border-radius:999px;margin:6px 0}
.ch-b{max-width:86%;border-radius:16px;overflow:hidden;flex:0 0 auto;user-select:text;-webkit-touch-callout:none;line-height:1.5}
.ch-b.her{align-self:flex-start;background:var(--panel);border:1px solid var(--line);border-bottom-left-radius:5px}
.ch-b.me{align-self:flex-end;background:var(--chip-on);border-bottom-right-radius:5px}
.ch-b .a{padding:7px 12px;font-style:italic;font-size:13.5px;color:var(--muted);background:color-mix(in srgb,var(--ink) 4%,transparent)}
.ch-b .a:before{content:"✦ ";color:var(--accent);font-style:normal}
.ch-b .s{padding:8px 12px;white-space:pre-wrap;overflow-wrap:anywhere}
.ch-b>*+*{border-top:1px solid color-mix(in srgb,var(--ink) 7%,transparent)}
.ch-b .t{font-size:10.5px;color:var(--muted);text-align:right;padding:0 10px 5px;border-top:none!important}
.ch-b.err{border:1px solid var(--bad)}
.ch-b .e{font-size:12px;color:var(--bad);padding:6px 12px;display:flex;gap:8px;align-items:center;border-top:none!important}
.ch-b .e button{font-size:12px;padding:3px 10px}
.ch-b.typing .s{color:var(--muted);font-style:italic}
.ch-b.init .t:before{content:"написала первой · "}
.ch-down{position:absolute;right:16px;bottom:calc(var(--comp,70px) + 12px);width:40px;height:40px;border-radius:50%;background:var(--panel);border:1px solid var(--line);box-shadow:0 4px 14px rgba(0,0,0,.25);display:none;place-items:center;font-size:16px;z-index:5;padding:0}
.ch-down.on{display:grid}
.ch-down i{position:absolute;top:-6px;right:-6px;background:var(--accent);color:var(--accent-ink);font-style:normal;font-size:10.5px;font-weight:700;border-radius:999px;padding:1px 6px}
.ch-comp{flex:0 0 auto;border-top:1px solid var(--line);padding:8px 10px calc(8px + env(safe-area-inset-bottom));background:var(--bg);display:flex;flex-direction:column;gap:6px}
.ch-edit{font-size:12px;color:var(--accent);display:flex;justify-content:space-between;align-items:center}
.ch-edit button{font-size:12px;padding:2px 8px}
.ch-blk{display:flex;gap:6px;align-items:flex-end}
.ch-blk textarea{flex:1;min-height:0;height:38px;max-height:118px;resize:none;border-radius:16px;padding:8px 12px;line-height:1.45;overflow-y:auto}
.ch-blk.act textarea{font-style:italic;color:var(--muted);border-color:color-mix(in srgb,var(--accent) 45%,var(--line))}
.ch-blk .k{width:22px;text-align:center;color:var(--accent);padding-bottom:9px;flex:0 0 auto}
.ch-blk .x{background:none;border-color:transparent;color:var(--muted);padding:6px 4px 8px;font-size:13px}
.ch-row{display:flex;gap:6px;align-items:center}
.ch-row .add{border-radius:999px;font-size:12.5px;padding:6px 11px}
.ch-row .add b{color:var(--accent)}
.ch-send{margin-left:auto;width:40px;height:40px;border-radius:50%;background:var(--accent);color:var(--accent-ink);border-color:var(--accent);font-weight:700;font-size:17px;padding:0;flex:0 0 auto}
.ch-menu{position:fixed;inset:0;z-index:50;background:rgba(0,0,0,.4);display:flex;align-items:flex-end;justify-content:center}
.ch-menu .in{background:var(--panel);width:100%;max-width:820px;border-radius:16px 16px 0 0;padding:10px 12px calc(14px + env(safe-area-inset-bottom));max-height:85vh;overflow:auto}
.ch-menu .in>button{display:block;width:100%;text-align:left;background:none;border-color:transparent;padding:12px 8px;font-size:15px}
.ch-menu .in>button.bad{color:var(--bad)}
.ch-menu h3{margin:6px 8px 10px;font-size:15px}
.ch-menu .opt{padding:8px}
.ch-menu .seg{display:flex;gap:4px;background:var(--chip);border-radius:10px;padding:3px;margin-top:6px}
.ch-menu .seg button{flex:1;border:none;background:none;padding:7px 4px;font-size:13px;color:var(--muted)}
.ch-menu .seg button.on{background:var(--panel);color:var(--ink);box-shadow:var(--shadow)}
.ch-menu .sw{display:flex;gap:10px;align-items:center;font-size:14.5px}
.ch-menu .sw input{width:auto}
.ch-menu select{width:auto}
`;
document.head.appendChild(Object.assign(document.createElement("style"), {textContent: css}));

const page = document.getElementById("page-chat");
const gone = r => { if(r.status===401){ location.reload(); return true; } };   // access reset: reload shows the «scan the QR» page
const J = async u => { const r = await fetch(u, {cache:"no-store"}); if(gone(r)) return new Promise(()=>{}); const j = await r.json(); if(!r.ok) throw new Error(j.error||r.status); return j; };
const P = async (u, b={}) => { const r = await fetch(u, {method:"POST", body:JSON.stringify(b)}); if(gone(r)) return new Promise(()=>{}); const j = await r.json().catch(()=>({})); if(!r.ok) throw new Error(j.error||r.status); return j; };
const e = s => esc(s==null?"":String(s));
const hm = t => new Date(t*1000).toTimeString().slice(0,5);
const dayKey = t => new Date(t*1000).toDateString();
function dayName(t){ const d=new Date(t*1000), n=new Date(), y=new Date(Date.now()-864e5);
  if(d.toDateString()===n.toDateString()) return "сегодня"; if(d.toDateString()===y.toDateString()) return "вчера";
  return d.toLocaleDateString("ru-RU",{day:"numeric",month:"long"}); }
const letter = name => e((name||"?").trim().charAt(0).toUpperCase());
const ava = (name, portrait) => `<div class="ch-ava" data-l="${letter(name)}">${portrait?`<img src="/out/${encodeURIComponent(portrait)}" alt="" onerror="this.parentNode.textContent=this.parentNode.dataset.l">`:letter(name)}</div>`;
function toast(msg){ const t=document.createElement("div"); t.className="card"; t.style.cssText="position:fixed;top:14px;left:50%;transform:translateX(-50%);z-index:60;padding:8px 14px";
  t.textContent=msg; document.body.appendChild(t); setTimeout(()=>t.remove(),2600); }
function menu(html, mount){ const m=document.createElement("div"); m.className="ch-menu"; m.innerHTML=`<div class="in">${html}</div>`;
  m.onclick=ev=>{ if(ev.target===m) m.remove(); }; document.body.appendChild(m); mount&&mount(m.querySelector(".in"),()=>m.remove()); return m; }

/* ---------------- routing: #chat (list), #chat/<id> (a chat), anything else -> Studio (studio.js) ---------------- */
let cur=null, poll=null, LOCAL=null;              // LOCAL: is this page open on the PC where Thymos runs
function route(){
  const h=location.hash;
  const studio=h.startsWith("#studio");
  document.getElementById("page-studio").style.display=studio?"":"none";
  page.style.display=studio?"none":"";
  document.body.classList.toggle("chat-open", h.startsWith("#chat/"));
  document.querySelectorAll("#navTabs button").forEach(b=>b.classList.toggle("on", (b.dataset.to==="studio")===studio));
  clearInterval(poll); poll=null;
  if(studio){ cur=null; if(window.STUDIO) STUDIO.show(); return; }
  if(h.startsWith("#chat/")) return openChat(decodeURIComponent(h.slice(6)));
  cur=null; showList();
}
addEventListener("hashchange", route);
window.CHATAPP={route, startGame:c=>startGame(c)};   // Studio's creator starts a game with a fresh character
// first start: no key for the model yet -> open Studio → «Модель» (only on this PC: the phone cannot set it)
J("/api/studio/status").then(st=>{ if(st.key_ok) return;
  fetch("/api/studio/model").then(r=>{ if(r.ok&&!location.hash.startsWith("#studio/model")) location.hash="#studio/model"; }); }).catch(()=>{});

/* ---------------- the list of games ---------------- */
async function showList(){
  let list=[]; try{ list=await J("/api/chat/list"); }catch(err){}
  const per={}; list.forEach(c=>per[c.char]=(per[c.char]||0)+1);     // several games with one character: tell them apart by date
  page.innerHTML=`<div class="ch-list"><div class="ch-top"><h2>Чаты</h2><button id="clPhone" title="Открыть на телефоне" hidden>📱 На телефон</button><button id="clSet" title="Уведомления и тихие часы">⚙</button><button id="clNew">+ Новая игра</button></div>
    ${list.length?list.map(c=>`<div class="card ch-item" data-id="${e(c.id)}">${ava(c.name,c.portrait)}
      <div class="b"><div class="n">${e(c.name)} <span class="ch-tag">${c.texting?"переписка":"сцена"}</span>${per[c.char]>1&&c.created?` <span class="ch-tag">игра от ${e(new Date(c.created*1000).toLocaleDateString("ru",{day:"numeric",month:"short"}))}</span>`:""}</div><div class="s">${e(c.last)}</div></div>
      <div class="r">${c.t?e(dayKey(c.t)===new Date().toDateString()?hm(c.t):dayName(c.t)):""}${c.unread?`<br><span class="ch-badge">${c.unread}</span>`:""}</div></div>`).join("")
    :`<div class="ch-empty">Пока ни одной игры.<br>Нажми «Новая игра» и выбери персонажа.<br><br><span class="hint">Персонажей создают в Studio → Создать.</span></div>`}</div>`;
  page.querySelectorAll(".ch-item").forEach(x=>x.onclick=()=>location.hash="#chat/"+encodeURIComponent(x.dataset.id));
  page.querySelector("#clNew").onclick=newGame;
  page.querySelector("#clSet").onclick=appSettings;
  const ph=page.querySelector("#clPhone"); ph.onclick=()=>location.hash="#studio/phone";
  if(LOCAL===null) LOCAL=await fetch("/api/studio/phone").then(r=>r.ok,()=>false);   // the QR is for a person at this PC
  ph.hidden=!LOCAL;
  J("/api/status").then(st=>{ if(st.memory_model!=="loading"||!page.querySelector(".ch-top")) return;
    page.querySelector(".ch-top").insertAdjacentHTML("afterend",'<div class="hint" style="margin:0 2px 10px">Скачиваю модель памяти (~2 ГБ), один раз. Первый ответ персонажа подождёт загрузку.</div>'); }).catch(()=>{});
}
// A new game with a character: at 3 saved games the one he has not played the longest goes, after he says yes.
async function startGame(char){
  let ch=await P("/api/chat/new",{char});
  if(ch.confirm_drop){
    const d=ch.confirm_drop, when=d.t?dayName(d.t)+" "+hm(d.t):"";
    if(!confirm(`С этим персонажем уже ${d.n} игры — храним не больше трёх.\nУдалится та, в которую ты дольше всего не заходил${when?" (последний ход — "+when+")":""}:\n«${d.last}»\n\nНачать новую игру?`)) return null;
    ch=await P("/api/chat/new",{char,drop:d.id});
  }
  location.hash="#chat/"+encodeURIComponent(ch.id);
  return ch;
}
async function newGame(){
  let chars=[]; try{ chars=await J("/api/studio/chars"); }catch(err){}
  menu(`<h3>С кем играем?</h3>${chars.length?chars.map(c=>`<button data-id="${e(c.id)}">${e(c.name||"без имени")}</button>`).join("")
      :`<div class="opt hint">Персонажей пока нет. Создай их в Studio → Создать.</div><button data-studio>Открыть «Создать»</button>`}`, (m,close)=>{
    m.querySelectorAll("button[data-id]").forEach(b=>b.onclick=async()=>{ b.disabled=true;
      try{ if(await startGame(b.dataset.id)) close(); else b.disabled=false; }catch(err){ toast(err.message); b.disabled=false; } });
    const s=m.querySelector("[data-studio]"); if(s) s.onclick=()=>{ close(); location.hash="#studio/create"; };
  });
}

/* ---------------- app settings: quiet hours, notifications ---------------- */
function b64u(s){ s=s.replace(/-/g,"+").replace(/_/g,"/"); s+="=".repeat((4-s.length%4)%4); return Uint8Array.from(atob(s),c=>c.charCodeAt(0)); }
async function enablePush(){
  if(!("serviceWorker" in navigator)||!window.isSecureContext||!("PushManager" in window)) throw new Error("уведомления работают только в установленном приложении по https-адресу");
  if(await Notification.requestPermission()!=="granted") throw new Error("уведомления запрещены в настройках телефона");
  const reg=await navigator.serviceWorker.ready, {key}=await J("/api/push/key");
  let sub=await reg.pushManager.getSubscription();
  if(sub && sub.options && sub.options.applicationServerKey){ const k=new Uint8Array(sub.options.applicationServerKey); if(btoa(String.fromCharCode(...k)).replace(/\+/g,"-").replace(/\//g,"_").replace(/=+$/,"")!==key){ await sub.unsubscribe(); sub=null; } }
  if(!sub) sub=await reg.pushManager.subscribe({userVisibleOnly:true, applicationServerKey:b64u(key)});
  await P("/api/push/subscribe", sub.toJSON());
}
async function appSettings(){
  const s=await J("/api/app/settings");
  const hours=sel=>Array.from({length:24},(_,h)=>`<option value="${h}"${h===sel?" selected":""}>${String(h).padStart(2,"0")}:00</option>`).join("");
  const perm=("Notification" in window)?Notification.permission:"unsupported";
  menu(`<h3>Уведомления и тихие часы</h3>
    <div class="opt"><div class="hint">Тихие часы: в это время она тебе первой не пишет</div>
      <div class="row" style="margin-top:6px">с <select id="qa">${hours(s.quiet[0])}</select> до <select id="qb">${hours(s.quiet[1])}</select></div></div>
    <div class="opt"><label class="sw"><input type="checkbox" id="pt"${s.push_text?" checked":""}> Показывать текст сообщения в уведомлении</label>
      <div class="hint">Выключено: только «имя: новое сообщение», переписку на экране блокировки не видно.</div></div>
    <div class="opt"><div class="hint">Уведомления на этом устройстве: ${perm==="granted"?"включены":perm==="denied"?"запрещены в настройках телефона":"выключены"}</div>
      <div class="row" style="margin-top:6px"><button id="pe">${perm==="granted"?"Подключить заново":"Включить уведомления"}</button><button id="ptest">Проверить</button></div></div>`, (m)=>{
    const save=()=>P("/api/app/settings",{quiet:[+m.querySelector("#qa").value,+m.querySelector("#qb").value],push_text:m.querySelector("#pt").checked}).then(()=>toast("Сохранено"),err=>toast(err.message));
    m.querySelector("#qa").onchange=save; m.querySelector("#qb").onchange=save; m.querySelector("#pt").onchange=save;
    m.querySelector("#pe").onclick=async()=>{ try{ await enablePush(); toast("Уведомления включены"); }catch(err){ toast(err.message); } };
    m.querySelector("#ptest").onclick=async()=>{ try{ const r=await P("/api/push/test"); toast(r.sent?"Отправлено — смотри уведомление":"Нет подключённых устройств: нажми «Включить уведомления»"); }catch(err){ toast(err.message); } };
  });
}

/* ---------------- a chat ---------------- */
let draft=[{k:"say",t:""}], editIdx=null, busy=false, seenCount=0, newBelow=0;
function bubbles(ch){
  let out="", day="";
  ch.messages.forEach((m,i)=>{
    if(m.t && dayKey(m.t)!==day){ day=dayKey(m.t); out+=`<div class="ch-day">${e(dayName(m.t))}</div>`; }
    const me=m.role==="user";
    out+=`<div class="ch-b ${me?"me":"her"}${m.error?" err":""}${m.init?" init":""}" data-i="${i}">${(m.blocks||[]).map(b=>`<div class="${b.k==="act"?"a":"s"}">${e(b.t)}</div>`).join("")}
      ${m.error?`<div class="e">Не дошло: ${e(m.error)} <button data-retry>Повторить</button></div>`:""}<div class="t">${m.t?hm(m.t):""}</div></div>`;
  });
  if(busy) out+=`<div class="ch-b her typing"><div class="s">печатает…</div></div>`;
  return out;
}
function composer(ch){
  const act=!ch.texting, send=`<button class="ch-send" id="cSend"${busy?" disabled":""}>↑</button>`;
  return `${editIdx!=null?`<div class="ch-edit">Изменение сообщения<button id="cEditX">✕ отмена</button></div>`:""}
    ${draft.map((b,i)=>`<div class="ch-blk ${b.k}" data-i="${i}">${act?`<span class="k">${b.k==="act"?"✦":""}</span>`:""}<textarea rows="1" placeholder="${b.k==="act"?"Что делаешь…":act?"Сказать…":"Сообщение…"}">${e(b.t)}</textarea>${draft.length>1?`<button class="x" data-x="${i}">✕</button>`:""}${act?"":send}</div>`).join("")}
    ${act?`<div class="ch-row"><button class="add" data-add="act"><b>✦</b> действие</button><button class="add" data-add="say">💬 речь</button>${send}</div>`:""}`;
}
function grow(t){ t.style.height="auto"; t.style.height=Math.min(t.scrollHeight+2,118)+"px"; }
function nearBottom(box){ return box.scrollHeight-box.scrollTop-box.clientHeight<80; }

async function openChat(id){
  let ch; try{ ch=await J("/api/chat/get?id="+encodeURIComponent(id)); }catch(err){ toast(err.message); location.hash="#chat"; return; }
  const fresh=!cur||cur.id!==id;
  if(fresh){ draft=[{k:"say",t:""}]; editIdx=null; busy=false; newBelow=0; }
  cur=ch; seenCount=ch.messages.length;
  page.innerHTML=`<div class="ch-bar"><button id="cBack">←</button>${ava(ch.name,ch.portrait)}<div class="who"><b>${e(ch.name)}</b><small id="cStatus">${ch.texting?"переписка":"сцена"}${ch.texting&&ch.initiative&&ch.initiative.on?" · пишет первой":""}</small></div><button id="cFeel" title="Её чувства">♡</button><button id="cMem" title="Память">☰</button><button id="cMore">⋯</button></div>
    <div class="ch-msgs" id="cMsgs">${bubbles(ch)}</div><button class="ch-down" id="cDown">↓<i hidden></i></button><div class="ch-comp" id="cComp">${composer(ch)}</div>`;
  page.style.position="relative";
  const box=page.querySelector("#cMsgs");
  box.scrollTop=box.scrollHeight;
  wire();
  P("/api/chat/seen",{id}).catch(()=>{});
  clearInterval(poll); poll=setInterval(()=>refresh(), 20000);
}
function wire(){
  const box=page.querySelector("#cMsgs"), down=page.querySelector("#cDown");
  page.querySelector("#cBack").onclick=()=>location.hash="#chat";
  page.querySelector("#cMore").onclick=chatMenu;
  page.querySelector("#cFeel").onclick=()=>location.hash="#studio/chat/app_"+encodeURIComponent(cur.id)+"/feel";
  page.querySelector("#cMem").onclick=()=>location.hash="#studio/chat/app_"+encodeURIComponent(cur.id)+"/memory";
  box.onscroll=()=>{ if(nearBottom(box)){ newBelow=0; } down.classList.toggle("on", !nearBottom(box)); const i=down.querySelector("i"); i.hidden=!newBelow; i.textContent=newBelow; };
  down.onclick=()=>{ box.scrollTo({top:box.scrollHeight,behavior:"smooth"}); newBelow=0; };
  wireBubbles(); wireComposer();
}
function wireBubbles(){
  const box=page.querySelector("#cMsgs");
  box.querySelectorAll("[data-retry]").forEach(b=>b.onclick=ev=>{ ev.stopPropagation(); act(()=>P("/api/chat/retry",{id:cur.id})); });
  box.querySelectorAll(".ch-b[data-i]").forEach(el=>{
    let tm=null;
    const open=()=>msgMenu(+el.dataset.i);
    el.addEventListener("contextmenu",ev=>{ ev.preventDefault(); open(); });
    el.addEventListener("pointerdown",()=>{ tm=setTimeout(open,480); });
    ["pointerup","pointerleave","pointercancel","pointermove"].forEach(x=>el.addEventListener(x,ev=>{ if(x!=="pointermove"||Math.abs(ev.movementY)>3) clearTimeout(tm); }));
  });
}
function wireComposer(){
  const comp=page.querySelector("#cComp");
  document.documentElement.style.setProperty("--comp", comp.offsetHeight+"px");
  comp.querySelectorAll(".ch-blk textarea").forEach(t=>{ grow(t);
    t.oninput=()=>{ draft[+t.closest(".ch-blk").dataset.i].t=t.value; grow(t); document.documentElement.style.setProperty("--comp", comp.offsetHeight+"px"); };
    t.onkeydown=ev=>{ if(ev.key==="Enter"&&(ev.ctrlKey||ev.metaKey)){ ev.preventDefault(); sendDraft(); } }; });
  comp.querySelectorAll("[data-x]").forEach(b=>b.onclick=()=>{ draft.splice(+b.dataset.x,1); redrawComposer(); });
  comp.querySelectorAll("[data-add]").forEach(b=>b.onclick=()=>{ draft.push({k:b.dataset.add,t:""}); redrawComposer(true); });
  const x=comp.querySelector("#cEditX"); if(x) x.onclick=()=>{ editIdx=null; draft=[{k:"say",t:""}]; redrawComposer(); };
  comp.querySelector("#cSend").onclick=sendDraft;
}
function redrawComposer(focusLast){
  const comp=page.querySelector("#cComp"); comp.innerHTML=composer(cur); wireComposer();
  if(focusLast){ const ts=comp.querySelectorAll("textarea"); ts[ts.length-1].focus(); }
}
function redrawMsgs(scrollToFirstNew){
  const box=page.querySelector("#cMsgs"), wasNear=nearBottom(box), before=seenCount;
  box.innerHTML=bubbles(cur); wireBubbles();
  const added=cur.messages.length-before;
  seenCount=cur.messages.length;
  const firstNew=added>0?box.querySelector(`.ch-b[data-i="${before}"]`):null;
  if(scrollToFirstNew||wasNear){
    // a long new reply opens at its start, not its end
    if(firstNew && firstNew.offsetHeight>box.clientHeight*0.6) box.scrollTop=firstNew.offsetTop-box.offsetTop-8;
    else box.scrollTop=box.scrollHeight;
    newBelow=0;
  } else if(added>0){ newBelow+=cur.messages.slice(before).filter(m=>m.role==="her").length; }
  box.onscroll&&box.onscroll();
}
function statusText(){ return (cur.texting?"переписка":"сцена")+(cur.texting&&cur.initiative&&cur.initiative.on?" · пишет первой":""); }
async function act(call){
  if(busy) return;
  busy=true; redrawMsgs(true); redrawComposer();
  const st=page.querySelector("#cStatus"); if(st) st.textContent="печатает…";
  const id=cur.id; let res=null;
  try{ res=await call(); }catch(err){ toast(err.message); try{ res=await J("/api/chat/get?id="+encodeURIComponent(id)); }catch(e2){} }
  if(!cur||cur.id!==id||location.hash!=="#chat/"+encodeURIComponent(id)) return;   // he left this chat meanwhile: its reply is saved, not drawn here
  if(res) cur=res;
  busy=false;
  if(st) st.textContent=statusText();
  redrawMsgs(true); redrawComposer();
  P("/api/chat/seen",{id:cur.id}).catch(()=>{});
}
function sendDraft(){
  const blocks=draft.map(b=>({k:b.k,t:b.t.trim()})).filter(b=>b.t);
  if(!blocks.length||busy) return;
  const idx=editIdx; draft=[{k:"say",t:""}]; editIdx=null;
  if(idx!=null) act(()=>P("/api/chat/edit",{id:cur.id,idx,blocks}));
  else { cur.messages.push({role:"user",blocks,t:Date.now()/1000}); act(()=>P("/api/chat/send",{id:cur.id,blocks})); }
}
// While she is "typing" the request can die with the app in the background (the phone freezes it): the reply is saved
// on the server all the same, so a refresh takes it from there as soon as it is there, and the chat is free again.
async function refresh(){
  if(!cur||document.hidden) return;
  const id=cur.id;
  try{
    const ch=await J("/api/chat/get?id="+encodeURIComponent(id));
    if(!cur||cur.id!==id) return;
    const last=ch.messages[ch.messages.length-1];
    if(busy && !(last&&last.role==="her"&&ch.messages.length>cur.messages.length)) return;
    if(ch.messages.length!==cur.messages.length||busy){
      cur=ch;
      if(busy){ busy=false; const st=page.querySelector("#cStatus"); if(st) st.textContent=statusText(); redrawComposer(); }
      redrawMsgs(false); P("/api/chat/seen",{id:cur.id}).catch(()=>{});
    }
  }catch(err){}
}
document.addEventListener("visibilitychange",()=>{ if(!document.hidden) refresh(); });

function msgMenu(i){
  const m=cur.messages[i]; if(!m||busy) return;
  const lastUser=cur.messages.map(x=>x.role).lastIndexOf("user");
  const herAfterLast=m.role==="her"&&i>lastUser&&lastUser>=0;
  const alts=herAfterLast?(cur.messages.slice(lastUser+1).find(x=>x.alts&&x.alts.length)||{}).alts||[]:[];
  menu(`${herAfterLast?`<button data-a="swipe">↻ Другой вариант ответа</button>`:""}
    ${alts.length?`<button data-a="alts">⇆ Прошлые варианты (${alts.length})</button>`:""}
    ${m.role==="user"?`<button data-a="edit">✎ Изменить</button>`:""}
    <button data-a="copy">⧉ Скопировать текст</button><button class="bad" data-a="del">Удалить сообщение</button>`, (mm,close)=>{
    mm.querySelectorAll("[data-a]").forEach(b=>b.onclick=async()=>{ close();
      const a=b.dataset.a;
      if(a==="swipe") act(()=>P("/api/chat/swipe",{id:cur.id}));
      if(a==="alts") menu(`<h3>Прошлые варианты</h3>${alts.map((t,n)=>`<button data-n="${n}" style="white-space:pre-wrap;font-size:13.5px;border-bottom:1px solid var(--line);border-radius:0">${e(t.length>400?t.slice(0,400)+"…":t)}</button>`).join("")}`,(am,aclose)=>
        am.querySelectorAll("[data-n]").forEach(x=>x.onclick=()=>{ aclose(); act(()=>P("/api/chat/pick_alt",{id:cur.id,n:+x.dataset.n})); }));
      if(a==="edit"){ editIdx=i; draft=m.blocks.map(x=>({k:x.k,t:x.t})); redrawComposer(true); }
      if(a==="copy"){ const t=m.blocks.map(x=>x.k==="act"?"*"+x.t+"*":x.t).join("\n\n"); try{ await navigator.clipboard.writeText(t); toast("Скопировано"); }catch(err){ toast("Не удалось скопировать"); } }
      if(a==="del"&&confirm("Удалить это сообщение?")){ cur=await P("/api/chat/delete",{id:cur.id,idx:i}); seenCount=cur.messages.length; redrawMsgs(false); }
    }); });
}
function chatMenu(){
  const ini=cur.initiative||{on:false,freq:"sometimes"};
  const F=[["rare","редко"],["sometimes","иногда"],["often","часто"]];
  menu(`<h3>${e(cur.name)}</h3>
    ${cur.texting?`<div class="opt"><label class="sw"><input type="checkbox" id="iOn"${ini.on?" checked":""}> Пишет первой</label>
      <div class="seg" id="iFreq">${F.map(([k,n])=>`<button data-f="${k}"${ini.freq===k?' class="on"':""}>${n}</button>`).join("")}</div>
      <div class="hint" style="margin-top:6px">Решает её характер: настроение, её день, сколько вы не говорили. Не пишет в тихие часы (⚙ в списке чатов) и когда спит.</div></div>`
      :`<div class="opt hint">Это сцена: здесь она первой не пишет — только в переписке.</div>`}
    <button data-a="newgame">Начать новую игру</button>
    <button class="bad" data-a="delchat">Удалить игру</button>`, (m,close)=>{
    m.querySelector('[data-a="newgame"]').onclick=async()=>{ const char=cur.char; close(); try{ await startGame(char); }catch(err){ toast(err.message); } };
    const save=async(on,freq)=>{ try{ cur=await P("/api/chat/initiative",{id:cur.id,on,freq}); const st=page.querySelector("#cStatus"); if(st) st.textContent="переписка"+(cur.initiative.on?" · пишет первой":""); }catch(err){ toast(err.message); } };
    const on=m.querySelector("#iOn"); if(on) on.onchange=()=>save(on.checked, (cur.initiative||ini).freq);
    m.querySelectorAll("#iFreq button").forEach(b=>b.onclick=()=>{ m.querySelectorAll("#iFreq button").forEach(x=>x.classList.toggle("on",x===b)); save(on?on.checked:true,b.dataset.f); });
    m.querySelector('[data-a="delchat"]').onclick=async()=>{ if(!confirm("Удалить игру с «"+cur.name+"»? Переписка пропадёт.")) return; close(); await P("/api/chat/delete_chat",{id:cur.id}); location.hash="#chat"; };
  });
}

route();
})();
