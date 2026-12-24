/* ===== Compteurs RPM (bêta) : un boîtier par joueur, en Bluetooth ===== */
let RPMM='off'; try{ const v=localStorage.getItem('arene_rpm'); if(v==='on'||v==='demo') RPMM=v; }catch(e){}
/* une case par joueur. state : off, wait, on, lost. round = tir du round en cours, last = dernier tir reçu */
const rpmSlot=()=>({state:'off',link:null,dev:null,tracker:null,battery:null,round:null,last:null,msg:''});
const RPM=[rpmSlot(),rpmSlot()];

function rpmSet(v){
  [0,1].forEach(rpmDrop); RPMM=v;
  try{ if(v==='off') localStorage.removeItem('arene_rpm'); else localStorage.setItem('arene_rpm',v); }catch(e){}
  draw();
}

/* ---- Liaison : un objet {write(octet), close(), shoot()} ---- */
/* dans l'appli iPhone, window.BeybeyNatif (dépôt beybey-ios) remplace le Bluetooth du navigateur */
async function rpmOpenNatif(S,onBytes,onLost){
  const pris=RPM.filter(o=>o!==S&&o.dev).map(o=>o.dev.id);
  const l=await window.BeybeyNatif.ouvrirBoitier({service:BBP.SERVICE,write:BBP.WRITE,notify:BBP.NOTIFY,id:S.dev&&S.dev.id,pris,onBytes,onLost});
  S.dev={id:l.id}; return l;
}
async function rpmOpenBle(S,onBytes,onLost){
  const d=S.dev||await navigator.bluetooth.requestDevice({filters:[{services:[BBP.SERVICE]}]});
  if(RPM.some(o=>o!==S&&o.dev&&o.dev.id===d.id)) throw new Error('doublon');
  S.dev=d;
  const srv=await (await d.gatt.connect()).getPrimaryService(BBP.SERVICE);
  const w=await srv.getCharacteristic(BBP.WRITE), n=await srv.getCharacteristic(BBP.NOTIFY);
  n.oncharacteristicvaluechanged=e=>{ const v=e.target.value; onBytes(new Uint8Array(v.buffer,v.byteOffset,v.byteLength)); };
  await n.startNotifications();
  d.ongattserverdisconnected=onLost;
  let file=Promise.resolve();   // une seule écriture Bluetooth à la fois
  return {
    write:b=>{ file=file.then(()=>w.writeValueWithoutResponse(new Uint8Array([b]))).catch(()=>{}); },
    close:()=>{ d.ongattserverdisconnected=null; try{ d.gatt.disconnect(); }catch(e){} }
  };
}
function rpmOpenDemo(S,onBytes){
  const box=BBP.createDemoBox(), envoie=L=>L.forEach(onBytes);
  return { write:b=>setTimeout(()=>envoie(b===BBP.CMD_DUMP?box.dump():box.status()),30), close:()=>{}, shoot:rpm=>envoie(box.shoot(rpm)) };
}

async function rpmConnect(p){
  const S=RPM[p]; if(S.state==='wait'||S.state==='on') return;
  S.state='wait'; S.msg=''; const essai=S.tracker=BBP.createTracker(); rpmPaint();
  let link=null;
  const actif=()=>RPM.includes(S)&&S.link===link;
  const recu=bytes=>{
    if(!actif()) return;
    const r=S.tracker.push(bytes);
    if(r.status) S.battery=r.status.battery;
    r.send.forEach(c=>S.link.write(c));
    if(r.launch!==null){ S.round=S.last=r.launch; }
    if(r.status||r.launch!==null) rpmPaint();
  };
  const perdu=()=>{ if(!actif()) return; S.state='lost'; S.link=null; rpmPaint(); };
  try{
    /* les paquets reçus avant la fin de l'ouverture sont gardés puis rejoués */
    const avant=[]; let pret=false;
    const opened=RPMM==='demo'?rpmOpenDemo(S,b=>pret?recu(b):avant.push(b)):await (window.BeybeyNatif?rpmOpenNatif:rpmOpenBle)(S,b=>pret?recu(b):avant.push(b),()=>perdu());
    if(S.tracker!==essai){ opened.close(); return; }   // abandonné entre-temps
    link=S.link=opened; S.state='on'; pret=true; avant.forEach(recu);
    link.write(BBP.CMD_STATUS); rpmPaint();
  }catch(e){
    if(S.tracker!==essai) return;
    const doublon=e&&e.message==='doublon', annule=e&&e.name==='NotFoundError'&&!S.dev;
    S.msg=annule?'':doublon?LT('Ce boîtier est déjà pris par l\'autre joueur.'):LT('Connexion impossible. Allume le boîtier et réessaie.');
    if(S.dev&&S.dev.gatt&&S.dev.gatt.connected) S.dev.gatt.disconnect();
    S.dev=null; S.state='off'; rpmPaint();   // le prochain essai rouvre la liste des appareils
  }
}
/* coupe et oublie le boîtier d'un joueur */
function rpmDrop(p){ const S=RPM[p]; if(S.link) S.link.close(); Object.assign(S,rpmSlot()); rpmPaint(); }
function rpmSwap(){ RPM.reverse(); rpmPaint(); }

/* ---- Appelés par le match ---- */
function rpmAuto(){ if(RPMM==='demo') [0,1].forEach(p=>{ if(RPM[p].state==='off') rpmConnect(p); }); }
function rpmReset(){ RPM.forEach(S=>S.round=null); }
function rpmGo(){ if(RPMM!=='demo') return; const id=run; RPM.forEach(S=>{ if(S.link&&S.link.shoot) setTimeout(()=>{ if(id===run&&S.link) S.link.shoot(Math.round(5000+Math.random()*6000)); },250+Math.random()*350); }); }

/* ---- Affichage ---- */
/* texte à incruster sur la vidéo : tir du round en cours, '' s'il n'y en a pas */
function rpmVideo(){ return [0,1].map(p=>RPMM!=='off'&&RPM[p].round?RPM[p].round+' RPM':''); }
function rpmTag(p){
  if(RPMM==='off'||!RPM.some(S=>S.state!=='off')) return '';
  return `<div class="rpm"><b data-rpm="${p}">${RPM[p].round||'—'}</b><small>RPM</small></div>`;
}
function rpmRows(){
  if(RPMM==='on'&&!navigator.bluetooth&&!window.BeybeyNatif) return `<div class="mut note">${LT('Ce navigateur ne sait pas utiliser le Bluetooth. Sur iPhone, Safari ne le permet pas : il faut une extension comme WebBLE, ou la future appli.')}</div>`;
  const rows=[0,1].map(p=>{ const S=RPM[p];
    const info=S.state==='on'?[LT('Connecté'),S.battery===null?'':S.battery+' %',S.last?LT('dernier tir')+' '+S.last+' RPM':''].filter(Boolean).join(' · ')
      :S.state==='wait'?LT('Connexion…'):S.state==='lost'?LT('Boîtier coupé'):LT('Pas de boîtier');
    const btn=S.state==='on'||S.state==='wait'?`<button class="chip" data-off="${p}" onclick="rpmDrop(${p})">${S.state==='on'?LT('Couper'):LT('Annuler')}</button>`
      :`<button class="chip" data-co="${p}" onclick="rpmConnect(${p})">${S.state==='lost'?LT('Reconnecter'):LT('Connecter')}</button>`;
    return `<div class="rpmr" style="--pc:${PCOL[p]}"><div class="grow"><b>J${p+1}</b><span>${info}</span>${S.msg?`<span class="rpme">${esc(S.msg)}</span>`:''}</div>${btn}</div>`; }).join('');
  return rows+`<button class="chip rpms" data-swap onclick="rpmSwap()" ${RPM.some(S=>S.state!=='off')?'':'disabled'}>${LT('Inverser J1 et J2')}</button>`;
}
function rpmCard(){
  if(RPMM==='off') return '';
  return `<div class="pcard rpmc" id="rpmc"><div class="sl">${LT('Compteurs RPM')}${RPMM==='demo'?' · '+LT('démo'):''}</div><div id="rpml">${rpmRows()}</div></div>`;
}
function rpmOptUI(){
  return '<div class="optl">Compteurs RPM (bêta)</div><div class="frame f3">'+[['off','Désactivé'],['on','Activé'],['demo','Démo']].map(([v,l])=>`<button class="${RPMM===v?'on':''}" onclick="rpmSet('${v}')"><span>${l}</span></button>`).join('')+'</div><div class="mut note">Un boîtier par joueur, qui envoie la vitesse du lancer. Démo : pour essayer sans matériel.</div>';
}
/* met à jour sans redessiner la page (le combat n'est pas interrompu) */
function rpmPaint(){
  const l=document.getElementById('rpml'); if(l) l.innerHTML=rpmRows();
  document.querySelectorAll('[data-rpm]').forEach(e=>{ e.textContent=RPM[+e.dataset.rpm].round||'—'; });
}

Object.assign(I18N.TXT,{"Compteurs RPM":"RPM counters","Compteurs RPM (bêta)":"RPM counters (beta)","démo":"demo","Démo":"Demo",
  "Connecter":"Connect","Reconnecter":"Reconnect","Couper":"Disconnect","Connecté":"Connected","Connexion…":"Connecting…","Boîtier coupé":"Counter lost","Pas de boîtier":"No counter",
  "dernier tir":"last launch","Inverser J1 et J2":"Swap P1 and P2",
  "Ce boîtier est déjà pris par l'autre joueur.":"The other player already uses this counter.",
  "Connexion impossible. Allume le boîtier et réessaie.":"Couldn't connect. Turn the counter on and try again.",
  "Ce navigateur ne sait pas utiliser le Bluetooth. Sur iPhone, Safari ne le permet pas : il faut une extension comme WebBLE, ou la future appli.":"This browser can't use Bluetooth. Safari on iPhone doesn't allow it: you need an extension such as WebBLE, or the future app.",
  "Un boîtier par joueur, qui envoie la vitesse du lancer. Démo : pour essayer sans matériel.":"One counter per player, sending the launch speed. Demo: try it without hardware."});
