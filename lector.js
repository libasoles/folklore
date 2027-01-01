(()=>{'use strict';
const ICON={play:'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="6 3 20 12 6 21 6 3"/></svg>',pause:'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="14" y="4" width="4" height="16" rx="1"/><rect x="6" y="4" width="4" height="16" rx="1"/></svg>'};
const article=document.getElementById('reading');if(!article)return;
const documentId=document.body.dataset.documentId||'ticio';
const positionKey='lector-audio-position:'+documentId;
const audioBase=(document.body.dataset.audioPrefix||'../audio/')+documentId+'/';
const blocks=[...article.querySelectorAll('h2,h3,p')];
// Use the same text nodes for the audio's text fingerprint and the on-screen position:
// note markers stay visible, but superscripts are never spoken or counted by the reading dot.
function speechNodes(el){
 if(!el)return [];
 const nodes=[],walker=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);let node;
 while((node=walker.nextNode()))if(!node.parentElement.closest('sup'))nodes.push(node);
 return nodes;
}
function rawText(i){return speechNodes(blocks[i]).map(node=>node.data).join('').replace(/\s+/g,' ').trim()}

// ── Prepared audio ──────────────────────────────────────────────────────────
// scripts/generar-audios.py writes one MP3 per unit (a paragraph with its continuation on the
// next page, a heading, or a whole numbered list) plus audio/<id>/manifest.json. A unit only
// plays if the fingerprint of its visible text still matches the one the audio was made from.
let manifest=null,voiceLabel='Jorge · México',audioState='idle',audioLoading=null;
const unitStart=[],unitByStart=new Map(),playable=new Map();// block → unit start; start → manifest entry; start → entry (verified)
const passages=new Map();
function passage(start){
 if(passages.has(start))return passages.get(start);
 const entry=unitByStart.get(start);let text='';const spans=[];
 for(let j=start;j<=(entry?entry.fin:start);j++){
  const part=rawText(j),hyphen=text.endsWith('-')&&/^\p{Ll}/u.test(part);
  if(hyphen){text=text.slice(0,-1);spans.at(-1).end--}else if(text)text+=' ';
  const from=text.length;text+=part;spans.push({index:j,start:from,end:text.length});
 }
 const result={text,spans};passages.set(start,result);return result;
}
async function fingerprint(text){
 const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text));
 return [...new Uint8Array(digest)].map(byte=>byte.toString(16).padStart(2,'0')).join('').slice(0,20);
}
function unitContaining(index){return unitByStart.get(unitStart[index]??-1)||null}
function playableStarts(){return [...playable.keys()].sort((a,b)=>a-b)}
function pageOf(i){return blocks[i]?.closest('.page')?.dataset.page||'1'}

const toast=document.createElement('div');toast.className='tts-toast';toast.setAttribute('role','status');toast.setAttribute('aria-live','polite');document.body.append(toast);
// With the screen off, a phone only lets the page keep sounding while it never falls silent between two passages:
// - Android (and the rest): Chrome loses its media service in the gap and Android mutes it, so two players overlap (see handOff).
// - iPhone, iPad and Safari: the audio session closes when a track ends by itself and a second player may be refused,
//   so a single player loops and changes track at the instant it wraps around (see wrapAround).
const singlePlayer=/iP(hone|ad|od)/.test(navigator.userAgent)||/Safari\//.test(navigator.userAgent)&&!/Chrom(e|ium)|Android/.test(navigator.userAgent);
function createPlayer(){const el=new Audio();el.preload='auto';el.preservesPitch=true;el.unit=null;return el}
let audio=createPlayer(),spare=singlePlayer?null:createPlayer();
// The toolbar shares the playback state with the paragraph buttons.
const player=document.createElement('div');player.className='tts-player';player.hidden=true;player.setAttribute('role','toolbar');player.setAttribute('aria-label','Lectura en voz alta');
player.innerHTML=`<div class="tts-player-inner"><div class="tts-player-group"><button type="button" class="tts-player-pause" aria-label="Pausar" title="Pausar"><svg class="tts-play-icon" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="6 3 20 12 6 21 6 3"/></svg><svg class="tts-pause-icon" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="14" y="4" width="4" height="16" rx="1"/><rect x="6" y="4" width="4" height="16" rx="1"/></svg></button><button type="button" class="tts-player-stop" aria-label="Detener" title="Detener"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="18" height="18" x="3" y="3" rx="2"/></svg></button><button type="button" class="tts-player-follow" aria-label="Seguir la lectura en el texto" title="Seguir la lectura en el texto" aria-pressed="true"><svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="3.5"/></svg><span aria-hidden="true">seguimiento<br>automático</span></button></div><button type="button" class="tts-player-close" aria-label="Cerrar la barra de lectura" title="Cerrar"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg></button></div>`;
const main=article.closest('main');main.prepend(player);
const playerPause=player.querySelector('.tts-player-pause'),playerFollow=player.querySelector('.tts-player-follow');
let follow=true;try{follow=localStorage.getItem('lector-seguimiento')!=='0'}catch{}
playerFollow.setAttribute('aria-pressed',String(follow));
function positionPlayer(){player.style.top=(document.querySelector('header')?.getBoundingClientRect().height||0)+'px'}
positionPlayer();addEventListener('resize',positionPlayer);
new ResizeObserver(positionPlayer).observe(document.querySelector('header'));
let lastFollowScroll=0;
function followDot(force=false){
 if(!follow||!active||paused||waiting||!readingDot.isConnected||!dotPlaced)return;
 const rect=readingDot.getBoundingClientRect(),top=Math.max(document.querySelector('header')?.getBoundingClientRect().bottom||0,player.hidden?0:player.getBoundingClientRect().bottom),bottom=innerHeight,margin=Math.min(72,(bottom-top)/4),followBottom=top+(bottom-top)*2/3;
 if(!force&&(rect.top>=top+margin&&rect.bottom<=followBottom||performance.now()-lastFollowScroll<400))return;
 lastFollowScroll=performance.now();scrollBy({top:rect.top-(top+(bottom-top)/3),behavior:reducedMotion.matches?'instant':'smooth'});
}
playerFollow.onclick=()=>{follow=!follow;playerFollow.setAttribute('aria-pressed',String(follow));try{localStorage.setItem('lector-seguimiento',follow?'1':'0')}catch{}followDot(true)};
playerPause.onclick=()=>{if(active)togglePause();else if(current>=0)start(current)};
player.querySelector('.tts-player-stop').onclick=()=>{if(active){paused=true;audio.pause();spare?.pause();if(!waiting)audio.currentTime=0;controls()}};
player.querySelector('.tts-player-close').onclick=()=>{stop(false);player.hidden=true};
let session=0,current=-1,active=false,paused=false,waiting=false,controller=null;
let lastSaved=null;try{lastSaved=JSON.parse(localStorage.getItem(positionKey)||(documentId==='ticio'?localStorage.getItem('ticio-audio-position'):null)||'null');}catch{}
let toastTimer=0;function message(text,link){clearTimeout(toastTimer);toast.textContent=text||'';if(link)toast.append(link);toast.classList.toggle('show',!!text);if(text&&!link)toastTimer=setTimeout(()=>toast.classList.remove('show'),7000)}
function status(){}
function remember(){if(current<0)return;lastSaved={block:current,page:pageOf(current),text:passage(current).text.slice(0,70)};try{localStorage.setItem(positionKey,JSON.stringify(lastSaved))}catch{}}
function wrap(el,i){const box=document.createElement('div');box.className='tts-row';el.before(box);box.append(el);const btn=document.createElement('button');btn.type='button';btn.className='tts-at';btn.hidden=true;btn.innerHTML=ICON.play;btn.title='Leer desde aquí';btn.setAttribute('aria-label','Leer desde '+(el.matches('h2,h3')?el.textContent:'este párrafo de la página '+pageOf(i)));btn.onclick=()=>{if(active&&playableFrom(i)===current)togglePause();else start(i)};box.append(btn)}
blocks.forEach(wrap);

async function loadAudio(){
 if(audioState==='ready')return true;
 if(location.protocol==='file:'){audioState='offline';return false}
 if(!audioLoading)audioLoading=(async()=>{
  try{
   const response=await fetch(audioBase+'manifest.json',{cache:'no-cache'});if(!response.ok)throw Error('sin manifest');
   const data=await response.json();
   if(data.documento!==documentId||data.version!==2||!Array.isArray(data.unidades))throw Error('manifest inválido');
   manifest=data;voiceLabel=data.nombre||voiceLabel;
   let stale=0;
   await Promise.all(data.unidades.map(async entry=>{
    if(!Number.isInteger(entry.inicio)||!Number.isInteger(entry.fin)||!blocks[entry.inicio]||!blocks[entry.fin]||!/^[a-f0-9]{20}\.mp3$/.test(entry.archivo)){stale++;return}
    for(let j=entry.inicio;j<=entry.fin;j++)unitStart[j]=entry.inicio;
    unitByStart.set(entry.inicio,entry);passages.delete(entry.inicio);
    let same=true;
    if(globalThis.crypto?.subtle)same=await fingerprint(passage(entry.inicio).text)===entry.visible;
    if(same){playable.set(entry.inicio,entry);blocks[entry.inicio].parentElement.querySelector('.tts-at').hidden=false}else stale++;
   }));
   audioState='ready';
   message(stale?stale+' pasaje'+(stale>1?'s':'')+' cambió desde que se generó el audio y no se puede escuchar. Regeneralo con scripts/generar-audios.py.':'');
  }catch{audioState='missing'}
 })();
 await audioLoading;audioLoading=null;return audioState==='ready';
}
function offline(){
 if(audioState==='offline'){const link=document.createElement('a');link.href='http://127.0.0.1:8765/';link.textContent=' Abrir lector local ↗';message('Para escuchar, abrí el lector con «Iniciar lector.command».',link)}
 else message('Este texto todavía no tiene audio preparado. Generalo con scripts/generar-audios.py.');
}

// Estimated speech clock: syllables are placed against the energy of the decoded MP3.
function syllables(word){
 const nuclei=[...word.matchAll(/[aeiouáéíóúü]+/gi)],cuts=[0];
 for(let n=1;n<nuclei.length;n++){
  const previous=nuclei[n-1],next=nuclei[n],start=previous.index+previous[0].length;
  const consonants=word.slice(start,next.index);
  const pair=consonants.slice(-2).toLowerCase();
  const onset=/^(?:[bcdfgpt]r|[bcfgp]l|ch|ll|rr)$/.test(pair)?2:1;
  cuts.push(Math.max(start,next.index-Math.min(onset,consonants.length)));
 }
 // Strong adjacent vowels and stressed weak vowels form separate syllables.
 for(const nucleus of nuclei)for(let j=1;j<nucleus[0].length;j++){
  const pair=nucleus[0].slice(j-1,j+1);
  if(/^[aáeéoó][aáeéoó]$/i.test(pair)||/[íú]/i.test(pair))cuts.push(nucleus.index+j);
 }
 cuts.sort((a,b)=>a-b);return [...new Set(cuts)].map((start,i,all)=>({start,end:all[i+1]??word.length}));
}
async function speechClock(buffer){
 try{
  const context=new OfflineAudioContext(1,1,44100),decoded=await context.decodeAudioData(buffer.slice(0));
  const data=decoded.getChannelData(0),rate=decoded.sampleRate,step=Math.max(1,Math.round(rate*.02)),energy=[];
  for(let start=0;start<data.length;start+=step){let sum=0,count=0;for(let j=start;j<Math.min(start+step,data.length);j+=4){sum+=data[j]*data[j];count++}energy.push(Math.sqrt(sum/Math.max(1,count)))}
  let peak=0;for(const level of energy)if(level>peak)peak=level;
  const threshold=Math.max(.003,peak*.06),cumulative=[0];
  for(const level of energy)cumulative.push(cumulative.at(-1)+(level>threshold?1:.025));
  return {cumulative,total:cumulative.at(-1),duration:decoded.duration};
 }catch{return null}
}
// The reading dot (one bead moving along the syllables of the whole unit).
const readingDot=document.createElement('span');readingDot.className='tts-syllable-dot';readingDot.setAttribute('aria-hidden','true');
const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)');
let dotFrame=0,dotTrack=null,dotX=0,dotY=0,dotLast=0,dotPlaced=false;
function hideDot(){cancelAnimationFrame(dotFrame);dotFrame=0;dotTrack=null;dotPlaced=false;readingDot.remove()}
function prepareDot(clock){
 hideDot();const {text,spans}=passage(current);
 const units=[];let weight=0;
 for(const word of text.matchAll(/[\p{L}\p{N}]+/gu)){
  for(const syllable of syllables(word[0])){
   const from=word.index+syllable.start,to=word.index+syllable.end;
   for(const span of spans){
    const first=Math.max(from,span.start),last=Math.min(to,span.end);if(first>=last)continue;
    const size=(1+Math.min(.35,(to-from)*.035))*(last-first)/(to-from);
    units.push({el:blocks[span.index],from:first-span.start,to:last-span.start,at:weight,size});weight+=size;
   }
  }
 }
 if(!units.length)return;
 dotTrack={el:units[0].el,units,weight,clock,text,nodes:[],raw:'',map:[],dirty:true};
 if(!dotTrack.el.parentElement.classList.contains('tts-current')){
  clearHighlight();dotTrack.el.parentElement.classList.add('tts-current');
  
 }
 dotTrack.el.parentElement.append(readingDot);dotLast=performance.now();dotFrame=requestAnimationFrame(moveDot);
}
function dotRange(unit){
 const track=dotTrack;
 if(track.el!==unit.el){track.el=unit.el;track.dirty=true;dotPlaced=false;track.el.parentElement.append(readingDot);clearHighlight();track.el.parentElement.classList.add('tts-current');}
 if(track.dirty){
  track.nodes=[];track.raw='';
  for(const node of speechNodes(track.el)){track.nodes.push({node,start:track.raw.length});track.raw+=node.data}
  track.map=[];let gap=false;
  for(let i=0;i<track.raw.length;i++){if(/\s/.test(track.raw[i])){if(track.map.length&&!gap){track.map.push(i);gap=true}}else{track.map.push(i);gap=false}}
  if(gap)track.map.pop();track.dirty=false;
 }
 const from=track.map[unit.from],to=track.map[unit.to-1];if(from===undefined||to===undefined)return null;
 const first=track.nodes.find(item=>from>=item.start&&from<item.start+item.node.length),last=track.nodes.find(item=>to>=item.start&&to<item.start+item.node.length);
 if(!first||!last)return null;const range=document.createRange();range.setStart(first.node,from-first.start);range.setEnd(last.node,to-last.start+1);
 const rects=[...range.getClientRects()];return rects.find(r=>r.width>0)||null;
}
function moveDot(now){
 if(!dotTrack||!active)return;dotFrame=requestAnimationFrame(moveDot);
 if(waiting||!Number.isFinite(audio.duration)||!audio.duration)return;
 let progress=Math.min(1,audio.currentTime/audio.duration);const clock=dotTrack.clock;
 if(clock){const frame=Math.min(clock.cumulative.length-1,audio.currentTime/clock.duration*(clock.cumulative.length-1)),i=Math.floor(frame),fraction=frame-i;progress=(clock.cumulative[i]+((clock.cumulative[i+1]??clock.total)-clock.cumulative[i])*fraction)/clock.total}
 const position=progress*dotTrack.weight,units=dotTrack.units;let index=units.findIndex(unit=>position<unit.at+unit.size);if(index<0)index=units.length-1;
 const unit=units[index],rect=dotRange(unit);if(!rect)return;
 const parent=dotTrack.el.parentElement.getBoundingClientRect(),x=rect.left+rect.width/2-parent.left,y=rect.bottom-parent.top+3;
 const dt=Math.min(50,Math.max(0,now-dotLast));dotLast=now;
 if(!dotPlaced||reducedMotion.matches){dotX=x;dotY=y;dotPlaced=true}else{const ease=1-Math.exp(-dt/85);dotX+=(x-dotX)*ease;dotY+=(y-dotY)*ease}
 readingDot.style.transform=`translate3d(${dotX.toFixed(2)}px,${dotY.toFixed(2)}px,0)`;
 readingDot.classList.toggle('is-visible',true);readingDot.classList.toggle('is-paused',paused||audio.paused);followDot();
}
const dotObserver=new MutationObserver(()=>{if(dotTrack)dotTrack.dirty=true});dotObserver.observe(article,{subtree:true,childList:true,characterData:true});
// Keep the screen on while audio is playing: once it turns off, mobile browsers suspend the page and the sound is lost.
// The browser drops the lock whenever the page is hidden, so it is requested again on return. Unsupported or denied: no effect.
let wakeLock=null,wakePending=false;
function wantsWakeLock(){return active&&!paused&&(waiting||!audio.paused||audio.ended)&&document.visibilityState==='visible'}
async function syncWakeLock(){
 if(!('wakeLock' in navigator)||wakePending)return;
 if(!wantsWakeLock()){const lock=wakeLock;wakeLock=null;lock?.release().catch(()=>{});return}
 if(wakeLock&&!wakeLock.released)return;
 wakePending=true;let granted=false;
 try{wakeLock=await navigator.wakeLock.request('screen');granted=true}catch{wakeLock=null}finally{wakePending=false}
 if(granted&&!wantsWakeLock())syncWakeLock();
}
document.addEventListener('visibilitychange',syncWakeLock);
function controls(){syncWakeLock();if('mediaSession' in navigator)navigator.mediaSession.playbackState=!active?'none':paused?'paused':'playing';playerPause.classList.toggle('is-paused',!active||paused);playerPause.setAttribute('aria-label',!active||paused?'Reanudar':'Pausar');playerPause.title=!active||paused?'Reanudar':'Pausar';playerPause.disabled=current<0;document.querySelectorAll('.tts-at').forEach(b=>{b.innerHTML=ICON.play;b.title='Leer desde aquí';b.removeAttribute('aria-pressed')});const b=active?blocks[current]?.parentElement.querySelector('.tts-at'):null;if(b){b.innerHTML=paused?ICON.play:ICON.pause;b.title=paused?'Reanudar lectura':'Pausar lectura';b.setAttribute('aria-pressed',String(!paused))}}
function clearHighlight(){document.querySelectorAll('.tts-current').forEach(e=>e.classList.remove('tts-current'))}
function highlight(){clearHighlight();blocks[current]?.parentElement.classList.add('tts-current')}
function visibleBlock(){const min=document.querySelector('header').getBoundingClientRect().bottom+15,max=innerHeight-15;for(let i=0;i<blocks.length;i++){const r=blocks[i].getBoundingClientRect();if(r.bottom>min&&r.top<max)return i}return Math.max(0,current)}
// First playable unit at or after a block (a unit that cannot play, e.g. only punctuation, is skipped).
function playableFrom(index){const unit=unitContaining(index);if(unit&&playable.has(unit.inicio))return unit.inicio;return playableStarts().find(start=>start>=index)??-1}
function nextStart(start){const end=unitByStart.get(start)?.fin??start;return playableStarts().find(s=>s>end)??-1}
function previousStart(index){const here=unitContaining(index)?.inicio??index;return playableStarts().filter(s=>s<here).at(-1)??-1}

// A unit is the audio of a passage: {start,url,clock}. Several are downloaded ahead, since the network may be slow or asleep with the screen off.
const AHEAD=3,OVERLAP=.5; // Every MP3 ends with at least .8 s of silence, so the overlap never covers a word.
const queue=new Map();let retryAt=0,filling=0,handOffTimer=0,lastTime=0;
async function fetchUnit(start,signal){
 const entry=playable.get(start);
 const response=await fetch(audioBase+entry.archivo,{signal});
 if(!response.ok)throw Error('No se pudo cargar el audio de este pasaje. Volvé a intentar.');
 const blob=await response.blob(),unit={start,url:URL.createObjectURL(blob),clock:null};
 // The clock only guides the reading dot: playback never waits for it.
 blob.arrayBuffer().then(speechClock).then(clock=>{unit.clock=clock;if(dotTrack?.unit===unit)dotTrack.clock=clock}).catch(()=>{});
 return unit;
}
function request(start){
 let item=queue.get(start);
 if(!item){
  item={unit:null};item.promise=fetchUnit(start,controller.signal).then(unit=>item.unit=unit);
  item.promise.catch(()=>{if(queue.get(start)===item)queue.delete(start)});queue.set(start,item);
 }
 return item.promise;
}
function readyUnit(start){return spare?.unit?.start===start?spare.unit:queue.get(start)?.unit||null}
async function fill(){
 const token=session;if(!active||filling===token||performance.now()<retryAt)return;filling=token;
 try{
  for(let n=0,next=nextStart(current);n<AHEAD&&next>=0;n++,next=nextStart(next)){
   if(!readyUnit(next))await request(next);
   if(token!==session)return;cue();
  }
 }catch{if(token===session)retryAt=performance.now()+3000}finally{if(filling===token)filling=0}
}
function discard(unit){if(unit)URL.revokeObjectURL(unit.url)}
function load(el,unit){if(el.unit!==unit)discard(el.unit);queue.delete(unit.start);el.unit=unit;el.loop=singlePlayer&&nextStart(unit.start)>=0;el.src=unit.url;el.playbackRate=1}
function unload(el){if(!el)return;el.pause();discard(el.unit);el.unit=null;el.loop=false;el.removeAttribute('src');el.load()}
// Leaves the next passage loaded in the spare player, once the end of the previous one has finished there.
function cue(){if(!spare||!active||!spare.paused&&!spare.ended)return;const unit=queue.get(nextStart(current))?.unit;if(unit&&spare.unit!==unit)load(spare,unit)}
function stop(announce=true){
 clearTimeout(handOffTimer);session++;active=false;paused=false;waiting=false;controller?.abort();
 for(const item of queue.values())item.promise.then(discard,()=>{});queue.clear();
 hideDot();unload(audio);unload(spare);clearHighlight();controls();
}
function play(token){
 const el=audio;
 el.play().catch(error=>{
  if(token!==session||el!==audio||error.name==='AbortError')return;
  if(error.name!=='NotAllowedError'){playbackFailed();return}
  // Some browsers only accept the player the reader tapped: go on with that one alone.
  if(spare?.unit){const unit=audio.unit;audio.unit=null;const tapped=spare;unload(audio);spare=null;audio=tapped;load(audio,unit);play(token);return}
  paused=true;controls();message('Tocá reproducir nuevamente para habilitar el audio.');
 });
}
function playbackFailed(){stop(false);message('No se pudo reproducir este audio. Volvé a intentar desde el párrafo.')}
// Changes to a downloaded passage. Everything up to play() is synchronous: a pause there would silence a phone with the screen off.
function switchTo(unit){
 clearTimeout(handOffTimer);lastTime=0;
 if(spare){if(spare.unit!==unit)load(spare,unit);[audio,spare]=[spare,audio]}
 else{audio.pause();load(audio,unit)}
 waiting=false;if(!paused)play(session);
 current=unit.start;remember();highlight();prepareDot(unit.clock);if(dotTrack)dotTrack.unit=unit;controls();fill();
}
function handOff(){
 if(!spare||!active||paused||waiting||!(audio.duration-audio.currentTime<=OVERLAP+.05))return;
 const unit=spare.unit;if(unit&&unit.start===nextStart(current)&&!spare.error)switchTo(unit);
}
function wrapAround(){const unit=readyUnit(nextStart(current));if(unit)switchTo(unit);else{audio.pause();advance(session)}}
async function playUnit(target,token){
 if(token!==session||!active)return;waiting=true;current=target;remember();highlight();controls();
 try{
  const unit=readyUnit(target)||await request(target);
  if(token!==session||!active||current!==target||!waiting)return;
  switchTo(unit);
 }catch(error){if(token!==session||current!==target||error.name==='AbortError')return;stop(false);message(error.message)}
}
function advance(token){if(token!==session||!active)return;const next=nextStart(current);if(next<0)stop(false);else playUnit(next,token)}
// Previous and next passage from the lock screen. The current one goes on sounding until the other is ready.
async function jump(target){
 if(!active||waiting||target<0)return;const token=session,from=current;
 try{
  const unit=readyUnit(target)||await request(target);if(token!==session||current!==from||waiting)return;
  const old=audio;switchTo(unit);if(old!==audio){if(paused)old.pause();else audio.addEventListener('playing',()=>{if(old!==audio)old.pause()},{once:true})}
 }catch(error){if(token===session&&error.name!=='AbortError')message(error.message)}
}
// iOS ignores the lock screen actions set before the audio is sounding, so they are set each time it starts.
function lockScreenActions(){
 if(!('mediaSession' in navigator))return;
 const actions={play(){if(paused)togglePause();else if(active&&!waiting&&audio.paused)play(session)},pause(){if(active&&!paused)togglePause()},stop(){stop()},previoustrack(){jump(previousStart(current))},nexttrack(){jump(nextStart(current))}};
 for(const [name,action] of Object.entries(actions))try{navigator.mediaSession.setActionHandler(name,action)}catch{}
}
for(const el of [audio,spare])if(el){
 el.addEventListener('play',syncWakeLock);el.addEventListener('pause',syncWakeLock);
 el.addEventListener('playing',()=>{if(el===audio)lockScreenActions()});
 el.addEventListener('ended',()=>{if(el===audio){if(!waiting)advance(session)}else cue()});
 el.addEventListener('error',()=>{if(el===audio&&active&&el.unit)playbackFailed()});
 // The reader has no way to rewind, so going back to the beginning while playing is the loop wrapping around.
 el.addEventListener('seeking',()=>{if(el===audio&&el.loop&&active&&!paused&&!waiting&&el.currentTime<.5)wrapAround()});
 el.addEventListener('timeupdate',()=>{
  if(el!==audio||!active||paused||waiting)return;
  if(el.loop&&el.currentTime<lastTime-1){wrapAround();return}
  lastTime=el.currentTime;fill();cue();
  const left=el.duration-el.currentTime;
  if(spare&&left<1.5){clearTimeout(handOffTimer);if(left<=OVERLAP)handOff();else handOffTimer=setTimeout(handOff,(left-OVERLAP)*1000)}
 });
}
async function start(index,startPaused=false){
 stop(false);const attempt=session;
 if(!(await loadAudio())){if(attempt===session)offline();return}
 if(attempt!==session)return;
 const first=playableFrom(Math.max(0,Math.min(blocks.length-1,Number(index))));
 if(first<0){message('No hay audio disponible desde este punto.');return}
 active=true;paused=startPaused;player.hidden=false;positionPlayer();controller=new AbortController();const token=++session;retryAt=0;
 if('mediaSession' in navigator){navigator.mediaSession.metadata=new MediaMetadata({title:document.getElementById('documentTitle')?.textContent||document.title,artist:voiceLabel})}
 if(singlePlayer&&navigator.audioSession)try{navigator.audioSession.type='playback'}catch{}
 await playUnit(first,token);
}
function togglePause(){if(!active)return;paused=!paused;controls();if(paused){audio.pause();spare?.pause()}else if(!waiting)play(session)}
addEventListener('keyup',event=>{if((event.code==='Space'||event.key===' ')&&event.target instanceof Element&&event.target.closest('.tts-at,.tts-player button'))event.preventDefault()});
addEventListener('keydown',event=>{
 if((event.code!=='Space'&&event.key!==' ')||event.altKey||event.ctrlKey||event.metaKey||event.shiftKey)return;
 const target=event.target;
 if(target instanceof Element&&(target.closest('input,textarea,select,a,[role="textbox"],[role="slider"],dialog[open]')||target.isContentEditable))return;
 if(target instanceof Element&&target.closest('button:not(.tts-at):not(.tts-player button)'))return;
 if(document.querySelector('dialog[open]'))return;
 event.preventDefault();if(event.repeat)return;
 if(active)togglePause();else start(visibleBlock());
});
// Keep the index aligned with the section at the top of the reading viewport.
const sidebar=document.querySelector('aside'),header=document.querySelector('header');
const sections=[...document.querySelectorAll('aside nav a[href^="#"]')].map(link=>({link,heading:document.getElementById(link.hash.slice(1))})).filter(section=>section.heading);
let currentSection=null,indexFrame=0;
function updateSection(){
 indexFrame=0;
 const readingLine=(header?.getBoundingClientRect().bottom||0)+40;
 let next=null;
 for(const section of sections){if(section.heading.getBoundingClientRect().top<=readingLine)next=section;else break}
 if(next!==currentSection){
  currentSection?.link.removeAttribute('aria-current');
  currentSection=next;
  currentSection?.link.setAttribute('aria-current','location');
 }
 if(currentSection&&sidebar?.getClientRects().length){
  const linkRect=currentSection.link.getBoundingClientRect(),sideRect=sidebar.getBoundingClientRect();
  if(linkRect.top<sideRect.top+16)sidebar.scrollTop-=sideRect.top+16-linkRect.top;
  else if(linkRect.bottom>sideRect.bottom-16)sidebar.scrollTop+=linkRect.bottom-sideRect.bottom+16;
 }
}
function scheduleSection(){if(!indexFrame)indexFrame=requestAnimationFrame(updateSection)}
addEventListener('scroll',scheduleSection,{passive:true});
addEventListener('resize',scheduleSection);
addEventListener('hashchange',scheduleSection);
const sectionResizeObserver=new ResizeObserver(scheduleSection);
sectionResizeObserver.observe(article);
if(header)sectionResizeObserver.observe(header);
if(sidebar)sectionResizeObserver.observe(sidebar);
scheduleSection();
loadAudio().then(ok=>{if(!ok)offline()});addEventListener('beforeunload',()=>controller?.abort());
})();
