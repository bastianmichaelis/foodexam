'use strict';
const KEY='ernaehrungsprofil-v1';
const labels={yes:'Esse ich',maybe:'Würde ich probieren',depends:'Kommt darauf an',no:'Esse ich nicht'};
let state={answers:{},notes:{},profile:{},custom:[]},group=0,mode='browse',saveFailed=false,batch=0,printing=false;
try{const s=localStorage.getItem(KEY);if(s)state=validate(JSON.parse(s));}catch(e){saveFailed=true;}
const $=id=>document.getElementById(id);
function validate(s){if(!s||typeof s!=='object'||Array.isArray(s))throw Error('Ungültiges Profil');const clean={answers:{},notes:{},profile:{},custom:[]};for(const key of ['answers','notes','profile']){if(s[key]&&(typeof s[key]!=='object'||Array.isArray(s[key])))throw Error('Ungültige Felder');for(const [k,v] of Object.entries(s[key]||{})){if(k==='__proto__'||k==='constructor'||k==='prototype')continue;if(typeof v!=='string')throw Error('Ungültige Werte');if(key==='answers'&&!labels[v])throw Error('Ungültige Auswahl');clean[key][k]=v.slice(0,10000);}}if(s.custom&&!Array.isArray(s.custom))throw Error('Ungültige Ergänzungen');const ids=new Set();for(const item of (s.custom||[])){if(!item||typeof item.id!=='string'||!item.id.startsWith('custom-')||ids.has(item.id)||typeof item.name!=='string'||!item.name.trim()||!Number.isInteger(item.group)||item.group<0||item.group>=GROUPS.length)throw Error('Ungültiges eigenes Lebensmittel');ids.add(item.id);clean.custom.push({id:item.id,name:item.name.slice(0,120),group:item.group});}return clean;}
function foods(){return GROUPS.flatMap((g,i)=>[...g.items,...state.custom.filter(c=>c.group===i)].map(f=>({...f,group:i})));}
function save(){if(account){queueAccountSave();return;}try{localStorage.setItem(KEY,JSON.stringify(state));saveFailed=false;$('saveStatus').textContent='Gespeichert in diesem Browser · Keine automatische Synchronisierung. Sichere dein Profil regelmäßig über „Profil sichern“.';}catch(e){saveFailed=true;$('saveStatus').textContent='Speichern im Browser nicht möglich. Bitte „Profil sichern“ verwenden, bevor du die Seite schließt.';}}
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=text;return n;}
function updateStats(){const all=foods(),done=all.filter(f=>state.answers[f.id]).length;$('progress').textContent=`${done} / ${all.length}`;$('bar').style.width=(done/all.length*100)+'%';$('progressCaption').textContent=done===all.length?'Alles beantwortet. Du kannst jederzeit etwas ändern.':`${Math.round(done/all.length*100)} % beantwortet · ${all.length-done} noch offen`;$('stats').replaceChildren(...Object.entries(labels).map(([v,l])=>el('span','',`${all.filter(f=>state.answers[f.id]===v).length} ${l}`)));renderNav();}
function renderNav(){$('groups').replaceChildren(...GROUPS.map((g,i)=>{const b=el('button',mode==='browse'&&group===i&&!$('search').value?'active':'');b.type='button';b.append(el('span','',g.name));const fs=foods().filter(f=>f.group===i);b.append(el('small','',`${fs.filter(f=>state.answers[f.id]).length}/${fs.length}`));b.onclick=()=>{group=i;batch=0;mode='browse';$('search').value='';render();};return b;}));}
function render(){updateStats();$('browse').classList.toggle('active',mode==='browse');$('summary').classList.toggle('active',mode==='summary');const query=$('search').value.trim().toLocaleLowerCase('de'),filter=$('filter').value;const selected=foods().filter(f=>(query?f.name.toLocaleLowerCase('de').includes(query):(mode==='summary'||f.group===group))&&(mode!=='summary'||state.answers[f.id]||state.notes[f.id])&&(filter==='all'||(filter==='open'?!state.answers[f.id]:state.answers[f.id]===filter)));$('heading').textContent=query?'Suchergebnisse':mode==='summary'?'Meine Auswahl':GROUPS[group].name;$('groupIndex').textContent=query?'SUCHE IN ALLEN GRUPPEN':mode==='summary'?'DEIN PERSÖNLICHES PROFIL':`GRUPPE ${String(group+1).padStart(2,'0')} / ${GROUPS.length}`;$('count').textContent=`${selected.length} Einträge`;const batchSize=printing?Math.max(1,selected.length):20;batch=Math.max(0,Math.min(batch,Math.ceil(selected.length/batchSize)-1));const visible=selected.slice(batch*batchSize,(batch+1)*batchSize);$('batchNav').hidden=selected.length<=batchSize;$('batchRange').textContent=`${batch*batchSize+1}–${Math.min((batch+1)*batchSize,selected.length)} von ${selected.length}`;$('batchPrevious').disabled=batch===0;$('batchNext').disabled=(batch+1)*batchSize>=selected.length;$('mobileGroup').value=String(group);$('list').replaceChildren();if(!selected.length)$('list').append(el('p','empty',mode==='summary'?'Hier erscheinen deine beantworteten Lebensmittel und Einträge mit Notizen.':'Keine passenden Einträge. Ändere die Suche oder den Filter.'));for(const f of visible){const card=el('article','food'),top=el('div','food-top');top.append(el('h3','',f.name));if(mode==='summary'||query)top.append(el('small','',GROUPS[f.group].name));card.append(top);const choices=el('div','choices');choices.setAttribute('role','group');choices.setAttribute('aria-label',f.name);for(const [value,label]of Object.entries(labels)){const b=el('button','choice'+(state.answers[f.id]===value?' selected':''),label);b.type='button';b.dataset.value=value;b.setAttribute('aria-pressed',String(state.answers[f.id]===value));b.onclick=()=>{if(state.answers[f.id]===value)delete state.answers[f.id];else state.answers[f.id]=value;save();if(mode==='summary'||$('filter').value!=='all'){render();}else{for(const btn of choices.children){btn.classList.toggle('selected',btn.dataset.value===state.answers[f.id]);btn.setAttribute('aria-pressed',String(btn.dataset.value===state.answers[f.id]));}updateStats();}};choices.append(b);}card.append(choices);const detail=el('details','note');if(state.notes[f.id])detail.open=true;detail.append(el('summary','',state.notes[f.id]?'Meine Zubereitung & Notizen':'Zubereitung / Konsistenz ergänzen'));const note=el('input');note.type='text';note.maxLength=1000;note.placeholder='z. B. nur püriert, ohne Stücke, bestimmte Marke …';note.value=state.notes[f.id]||'';note.setAttribute('aria-label','Notiz zu '+f.name);note.oninput=()=>{if(note.value)state.notes[f.id]=note.value;else delete state.notes[f.id];save();};detail.append(note);card.append(detail);$('list').append(card);}$('add').hidden=mode==='summary'||!!query;document.querySelector('.pager').hidden=mode==='summary'||!!query;$('previous').disabled=group===0;$('next').disabled=group===GROUPS.length-1;}
function setProfile(){document.querySelectorAll('[data-profile]').forEach(n=>{n.value=state.profile[n.dataset.profile]||'';n.oninput=()=>{state.profile[n.dataset.profile]=n.value;save();};});}
$('browse').onclick=()=>{mode='browse';render();};$('summary').onclick=()=>{mode='summary';batch=0;$('search').value='';$('filter').value='all';render();};$('search').oninput=()=>{batch=0;render();};$('filter').onchange=()=>{batch=0;render();};
$('previous').onclick=()=>{group=Math.max(0,group-1);batch=0;render();$('heading').scrollIntoView({block:'start',behavior:'smooth'});};$('next').onclick=()=>{group=Math.min(GROUPS.length-1,group+1);batch=0;render();$('heading').scrollIntoView({block:'start',behavior:'smooth'});};
$('add').onsubmit=e=>{e.preventDefault();const name=$('custom').value.trim();if(!name)return;if(foods().some(f=>f.group===group&&f.name.toLocaleLowerCase('de')===name.toLocaleLowerCase('de'))){alert('Dieser Eintrag ist in der Gruppe bereits vorhanden.');return;}state.custom.push({id:'custom-'+customId(),group,name});$('custom').value='';$('filter').value='all';batch=Math.floor((foods().filter(f=>f.group===group).length-1)/20);save();render();};
$('export').onclick=()=>{const data={schemaVersion:1,exportedAt:new Date().toISOString(),...state,readableSelection:foods().filter(f=>state.answers[f.id]||state.notes[f.id]).map(f=>({group:GROUPS[f.group].name,food:f.name,status:labels[state.answers[f.id]]||'Noch offen',note:state.notes[f.id]||''}))};const blob=new Blob([JSON.stringify(data,null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=el('a');a.href=url;a.download='Mein_Ernaehrungsprofil_'+new Date().toISOString().slice(0,10)+'.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),3000);};
$('import').onclick=()=>$('file').click();$('file').onchange=async()=>{const f=$('file').files[0];if(!f)return;try{if(f.size>5000000)throw Error('Datei zu groß');const parsed=JSON.parse(await f.text());if(parsed.schemaVersion!==1)throw Error('Unbekanntes Dateiformat');const imported=validate(parsed);if(!confirm('Das geladene Profil ersetzt deine aktuelle Auswahl. Vorher bei Bedarf über „Profil sichern“ eine Kopie speichern. Fortfahren?'))return;state=imported;save();setProfile();render();}catch(e){alert('Das Profil konnte nicht geladen werden: '+e.message);}$('file').value='';};
$('print').onclick=()=>{const previous={mode,query:$('search').value,filter:$('filter').value,profile:document.querySelector('.profile').open,batch};mode='summary';batch=0;$('search').value='';$('filter').value='all';document.querySelector('.profile').open=true;printing=true;render();window.print();printing=false;batch=previous.batch;mode=previous.mode;$('search').value=previous.query;$('filter').value=previous.filter;document.querySelector('.profile').open=previous.profile;render();};
$('mobileGroup').replaceChildren(...GROUPS.map((g,i)=>{const option=el('option','',g.name);option.value=String(i);return option;}));
$('mobileGroup').onchange=()=>{group=Number($('mobileGroup').value);batch=0;mode='browse';$('search').value='';render();};
$('batchPrevious').onclick=()=>{batch--;render();$('heading').scrollIntoView({block:'start',behavior:'smooth'});};
$('batchNext').onclick=()=>{batch++;render();$('heading').scrollIntoView({block:'start',behavior:'smooth'});};
setProfile();render();if(saveFailed)$('saveStatus').textContent='Der bisherige Browserstand konnte nicht geladen werden. Lade eine Sicherung oder sichere neue Angaben vor dem Schließen.';

// Eigene Lebensmittel auch bei HTTP-Zugriff über eine LAN-IP ermöglichen.
function customId(){
  if(globalThis.crypto?.randomUUID)return globalThis.crypto.randomUUID();
  if(globalThis.crypto?.getRandomValues){
    const bytes=new Uint8Array(16);globalThis.crypto.getRandomValues(bytes);
    return Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('');
  }
  return Date.now().toString(36)+'-'+Math.random().toString(36).slice(2)+'-'+Math.random().toString(36).slice(2);
}

// ---------------------------------------------------------------- Benutzerkonto
// Angemeldet: Speichern im Konto auf dem Server. Abgemeldet: wie bisher im Browser.
let account=null,revision=0,dirty=false,saving=false,saveTimer=null,registration=true,authAction='login';
const EMPTY=()=>({answers:{},notes:{},profile:{},custom:[]});
function hasContent(s){return Object.keys(s.answers).length||Object.keys(s.notes).length||Object.values(s.profile).some(v=>v)||s.custom.length;}
function status(text){$('saveStatus').textContent=text;}
async function api(method,path,body){
  const opts={method,credentials:'same-origin',headers:{'X-Foodexam':'1'}};
  if(method!=='GET'){opts.headers['Content-Type']='application/json';opts.body=JSON.stringify(body||{});}
  const r=await fetch(path,opts);let data=null;try{data=await r.json();}catch(e){}
  if(!r.ok){const err=Error((data&&data.error)||`Serverfehler (${r.status})`);err.status=r.status;err.data=data;throw err;}
  return data;
}
function queueAccountSave(){dirty=true;status('Wird gespeichert …');clearTimeout(saveTimer);saveTimer=setTimeout(pushState,700);}
async function pushState(){
  saveTimer=null;if(saving||!dirty||!account)return;saving=true;dirty=false;
  try{const r=await api('PUT','/api/state',{state,revision});revision=r.revision;if(!dirty)status(`Gespeichert in deinem Konto „${account}“ · auf allen Geräten verfügbar, auf denen du angemeldet bist.`);}
  catch(e){
    if(e.status===409){alert('Dein Profil wurde inzwischen auf einem anderen Gerät geändert. Der dortige Stand wird jetzt geladen; deine letzte Änderung hier ging dabei verloren.');dirty=false;await loadAccountState();}
    else if(e.status===401){alert('Deine Anmeldung ist abgelaufen. Bitte melde dich erneut an, damit deine Änderungen gespeichert werden.');dirty=true;setAccount(null,true);openAccount();}
    else{dirty=true;status('Speichern im Konto fehlgeschlagen ('+e.message+'). Neuer Versuch in wenigen Sekunden …');clearTimeout(saveTimer);saveTimer=setTimeout(pushState,5000);}
  }finally{saving=false;if(dirty&&account&&!saveTimer)saveTimer=setTimeout(pushState,700);}
}
async function loadAccountState(){
  const r=await api('GET','/api/state');revision=r.revision;state=r.state?validate(r.state):EMPTY();
  setProfile();render();status(`Angemeldet als „${account}“ · Angaben werden automatisch in deinem Konto gespeichert.`);return r;
}
function localState(){try{const s=localStorage.getItem(KEY);return s?validate(JSON.parse(s)):EMPTY();}catch(e){return EMPTY();}}
function setAccount(name,keepState){
  account=name;const b=$('accountButton');b.hidden=false;b.textContent=name?'👤 '+name:'Anmelden';b.classList.toggle('signed-in',!!name);
  b.setAttribute('aria-label',name?'Konto '+name:'Anmelden oder Konto erstellen');
  if(!name&&!keepState){clearTimeout(saveTimer);dirty=false;revision=0;state=localState();setProfile();render();save();}
}
function openAccount(){
  $('authForm').hidden=!!account;$('accountPanel').hidden=!account;$('accountName').textContent=account||'';
  $('registerButton').hidden=!registration;$('registerNote').hidden=!registration;
  for(const id of ['authError','passwordError','deleteError'])$(id).textContent='';
  if(!$('accountDialog').open)$('accountDialog').showModal();
  (account?$('logoutButton'):$('authUser')).focus();
}
async function signedIn(name,isNew){
  const guest=localState();account=name;setAccount(name,true);
  const r=await api('GET','/api/state');revision=r.revision;
  if(!r.state&&hasContent(guest)&&confirm(isNew?'Sollen deine bisherigen Angaben aus diesem Browser in dein neues Konto übernommen werden?':'Dein Konto ist noch leer. Sollen deine bisherigen Angaben aus diesem Browser übernommen werden?')){
    state=guest;dirty=true;await pushState();
    if(!dirty){try{localStorage.removeItem(KEY);}catch(e){}}
    setProfile();render();
  }else{state=r.state?validate(r.state):EMPTY();setProfile();render();status(`Angemeldet als „${account}“ · Angaben werden automatisch in deinem Konto gespeichert.`);}
}
$('accountButton').onclick=openAccount;$('accountClose').onclick=()=>$('accountDialog').close();
$('authForm').addEventListener('click',e=>{if(e.target.type==='submit')authAction=e.target.value;});
$('authForm').onsubmit=async e=>{
  e.preventDefault();const action=(e.submitter&&e.submitter.value)||authAction,username=$('authUser').value.trim().toLowerCase(),password=$('authPassword').value;
  if(!username||!password){$('authError').textContent='Bitte Benutzername und Passwort eingeben.';return;}
  for(const b of $('authForm').querySelectorAll('button'))b.disabled=true;
  try{const r=await api('POST',action==='register'?'/api/register':'/api/login',{username,password});$('authPassword').value='';$('accountDialog').close();await signedIn(r.user,action==='register');}
  catch(err){$('authError').textContent=err.message;}
  finally{for(const b of $('authForm').querySelectorAll('button'))b.disabled=false;}
};
$('logoutButton').onclick=async()=>{
  if(dirty||saving){await pushState();if(dirty&&!confirm('Die letzten Änderungen konnten noch nicht gespeichert werden. Trotzdem abmelden?'))return;}
  try{await api('POST','/api/logout');}catch(e){}
  $('accountDialog').close();setAccount(null);
  status('Abgemeldet. Angaben werden jetzt wieder nur in diesem Browser gespeichert.');
};
$('passwordForm').onsubmit=async e=>{
  e.preventDefault();try{await api('POST','/api/password',{current:$('currentPassword').value,new:$('newPassword').value});$('passwordForm').reset();$('passwordError').textContent='';alert('Passwort geändert. Andere Geräte wurden abgemeldet.');}
  catch(err){$('passwordError').textContent=err.message;}
};
$('deleteForm').onsubmit=async e=>{
  e.preventDefault();if(!confirm('Konto und alle gespeicherten Angaben wirklich endgültig löschen?'))return;
  try{await api('POST','/api/delete-account',{password:$('deletePassword').value});$('deleteForm').reset();$('accountDialog').close();clearTimeout(saveTimer);dirty=false;setAccount(null);status('Konto gelöscht. Angaben werden jetzt wieder nur in diesem Browser gespeichert.');}
  catch(err){$('deleteError').textContent=err.message;}
};
window.addEventListener('beforeunload',e=>{if(account&&(dirty||saving)){pushState();e.preventDefault();e.returnValue='';}});
(async()=>{
  try{const me=await api('GET','/api/me');registration=me.registration;if(me.user){account=me.user;setAccount(me.user,true);status('Konto wird geladen …');await loadAccountState();}else setAccount(null,true);}
  catch(e){if(account){status('Dein Konto konnte nicht geladen werden ('+e.message+'). Bitte Seite neu laden.');}}
  // Ohne Server-API (z. B. reine Datei-Auslieferung) bleibt die Kontofunktion ausgeblendet.
})();
