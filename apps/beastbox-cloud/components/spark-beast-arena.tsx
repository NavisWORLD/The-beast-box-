'use client';
import {useActiveBeastName} from '@/components/use-active-beast-name';
import {useUniverseMotion} from './use-universe-motion';
import {useCallback,useEffect,useMemo,useRef,useState} from 'react';
import {Hand,Music,Volume2,VolumeX,Zap} from 'lucide-react';
const LEARNER_KEY='beastbox-pocket-learner-v1:';
import SparkBeastCompanion,{type Genome} from './spark-beast-companion';
import {useBeastSession} from './beast-session';
import {careAction,shownName} from '../lib/companion/session.mjs';
import {buildMoveset,nextAttackDelay,pickAttack,roamAt,roarFor} from '../lib/companion/beast-moves.mjs';
import type {BaseLook,CreatureProfile} from '../lib/creature-profile';
import styles from './spark-beast-arena.module.css';
import {useBeastAudio} from './use-beast-audio';
import type {RigDriver} from './spark-rig';
import {attachLearner,callBeast,createPocket,setSenses} from '../lib/zeref/zeref-pocket.mjs';
import {learningSummary,restoreLearner} from '../lib/zeref/pocket-learner.mjs';
import {appendLivePocketEvents,loadLivePocketStore} from '../lib/zeref/live-pocket-experience-store.mjs';
import {ZEREF_PROFILE} from '../lib/zeref/zeref-mind.mjs';
import {recordArrival,recordCare,recordCombo} from '../lib/zeref/pocket-journal';

type VisualState='idle'|'listening'|'thinking'|'remembering'|'observing'|'sleeping'|'celebrating'|'halted';
type Move=NonNullable<ReturnType<typeof pickAttack>>;
type Moveset=ReturnType<typeof buildMoveset>;
type Particle={x:number;y:number;vx:number;vy:number;life:number;max:number;size:number;hue:number};
type Fx={move:Move;start:number;from:{x:number;y:number};to:{x:number;y:number};particles:Particle[];struck:boolean;seed:number};

/** Tiny deterministic PRNG for particle scatter (seeded from the move, never unseeded). */
function lcg(seed:number){let s=seed>>>0||1;return()=>{s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296;};}

/**
 * The live habitat creature on /beast-cage. It wraps the existing Spark Beast
 * renderer (same sprite, gait and generated voice) and adds seeded roaming,
 * a roar and attack effects. Moves come from the recorded-seed genome, so each
 * beast fights differently. Sound stays off until the visitor taps.
 */
export default function SparkBeastArena({profile,fallbackLook='nebula',state='idle',label,rig=true,preferSavedBeast=false}:{
 profile?:CreatureProfile|null;fallbackLook?:BaseLook;state?:VisualState;label?:string;
 /** High-quality ZEREF rig + dimensional-pocket roaming (default). false = original pixel sprite. */
 rig?:boolean;
 /** Keep a verified saved creature authoritative over an unrelated starter display profile. */
 preferSavedBeast?:boolean;
}){
 const {session,change}=useBeastSession();
 const root=useRef<HTMLDivElement>(null),fxCanvas=useRef<HTMLCanvasElement>(null),flash=useRef<HTMLDivElement>(null);
 const [genome,setGenome]=useState<Genome|null>(null);
 const [toolsOpen,setToolsOpen]=useState(true);
 useEffect(()=>{if(window.matchMedia('(max-width:560px)').matches)setToolsOpen(false);},[]);
 const [sound,setSound]=useState(false),soundRef=useRef(false),userMuted=useRef(false);
 const {reduced}=useUniverseMotion();
 const [visible,setVisible]=useState(true);
 const [toast,setToast]=useState<{text:string;crit:boolean;id:number}|null>(null);
 const [phase,setPhase]=useState<'idle'|'charge'|'strike'>('idle');
 const counter=useRef(0),fx=useRef<Fx|null>(null),busy=useRef(false);
 const roamPos=useRef({x:0,y:0});
 const moveset:Moveset|null=useMemo(()=>genome?buildMoveset(genome):null,[genome]);
 const onGenome=useCallback((next:Genome)=>setGenome(next),[]);
 const core=genome&&session?.beast&&genome.seed===session.beast.seed?session.beast.behavior:null;
 const canonicalSaved=preferSavedBeast&&!!session?.beast?.qbeast;
 const guide=rig&&!profile&&!canonicalSaved;
 const activeName=useActiveBeastName();
 const name=core?shownName(session.beast):guide?'Zeref':activeName||genome?.names?.[2]||genome?.names?.[1]||profile?.name||'Spark Beast';
 // DIMENSIONAL POCKET: seeded places (moon pools, crystals, portals) the rig explores on its own.
 // A saved Beast with a live behavior core keeps that core's authoritative position instead.
 const journalId=canonicalSaved?session.beast.qbeast.profile.id:guide?ZEREF_PROFILE.id:(profile?.id||'preview');
 // Only the canonical saved Zeref identity enters this action/outcome stream. The separate bb-7f9c2a03 Moonwraith profile stays isolated.
 const experienceId=canonicalSaved&&session?.beast?.qbeast?.profile?.id==='bb-deada969'?'bb-deada969':null;
 const experienceKey=experienceId?`beastbox-live-pocket-experiences-v1:${experienceId}`:null;
 const experienceChain=useRef<any>(null);
 if(experienceChain.current?.identity!==experienceId)experienceChain.current=null;
 const [diaryStage,setDiaryStage]=useState(1);
 const [pocketPlace,setPocketPlace]=useState<{name:string;kind:string}|null>(null);
 // No leash: the rig pocket now runs for saved beasts too. The beast picks its own goals (explore,
 // visit, rest, play) with a small learner persisted per beast on this device; it only comes over when
 // called or tapped. The saved behaviour core still receives care; it no longer pins the position.
 const pocket=useMemo(()=>{
  if(!rig||!genome)return null;
  const p=createPocket({digest:guide?'zeref-moonwraith':genome.seed,key:journalId,reduced});
  let raw=null;try{raw=JSON.parse(localStorage.getItem(LEARNER_KEY+journalId)||'null');}catch{}
  return attachLearner(p,restoreLearner(raw));
 },
  // eslint-disable-next-line react-hooks/exhaustive-deps
  [rig,genome?.seed,guide,journalId,reduced]);
 useEffect(()=>{
  if(!pocket?.learner)return;
  const save=()=>{try{localStorage.setItem(LEARNER_KEY+journalId,JSON.stringify(pocket.learner));}catch{}
   window.dispatchEvent(new CustomEvent('beastbox:pocket-learning',{detail:{journalId,goal:pocket.goal,summary:learningSummary(pocket.learner,pocket.pois)}}));};
  save();const iv=window.setInterval(save,4000);
  const onHide=()=>{if(document.hidden)save();};document.addEventListener('visibilitychange',onHide);
  const onSense=(e:Event)=>{const d=(e as CustomEvent).detail;if(d?.schema==='local-measurement-v1'&&d.kind==='microphone')setSenses(pocket,{sound:d.active?{active:true,level:Number(d.level)||0}:null});};
  window.addEventListener('beastbox:local-sensor-level',onSense);
  const onCall=()=>callBeast(pocket);window.addEventListener('beastbox:call-beast',onCall);
  return()=>{save();window.clearInterval(iv);document.removeEventListener('visibilitychange',onHide);window.removeEventListener('beastbox:local-sensor-level',onSense);window.removeEventListener('beastbox:call-beast',onCall);};
 },[pocket,journalId]);
 const feet=useRef({x:0,y:0,at:-9});
 const savedStage=Number(session?.beast?.nativeStage||session?.beast?.stage)||1;
 const rigDriver:RigDriver|null=useMemo(()=>rig?{
  pocket,busy:()=>busy.current,stage:guide?diaryStage:Math.min(5,savedStage+1),
  onPocket:(p:any)=>{
   const node=root.current;if(!node)return;
   const now=performance.now();
   if(now-feet.current.at>1000){
    const mover=node.querySelector('[data-beast-sprite]')?.parentElement as HTMLElement|null;
    const box=node.getBoundingClientRect(),m=mover?.getBoundingClientRect();
    if(m&&box.width){feet.current={x:(m.left+m.width/2-box.left)/box.width*100,y:(m.top+m.height*.9-box.top)/box.height*100,at:now};
     node.style.setProperty('--feet-x',feet.current.x.toFixed(1)+'%');node.style.setProperty('--feet-y',feet.current.y.toFixed(1)+'%');}
    node.dataset.pocketPhase=p.phase;
   }
   const rect=node.getBoundingClientRect();
   node.style.setProperty('--roam-x',(p.x*rect.width*.3).toFixed(1)+'px');
   node.style.setProperty('--roam-y',(p.y*rect.height*.16).toFixed(1)+'px');
   node.style.setProperty('--roam-face','1');
  },
  onEvent:(ev:any,m:any)=>{
   // Record only real pocket outcomes for canonical bb-deada969. The helper
   // rejects malformed chains and never sends records to a server or trainer.
   if(experienceId&&experienceKey){
    try{
     if(!experienceChain.current)experienceChain.current={...loadLivePocketStore(localStorage,experienceKey,experienceId),identity:experienceId};
     const result=appendLivePocketEvents(localStorage,experienceKey,experienceChain.current,{
      identity:experienceId,events:[ev],pocket,learner:pocket?.learner,energy:m?.energy
     });
     if(result.ok){
      experienceChain.current={...result.chain,identity:experienceId};
      if(result.added){
       const node=root.current;
       if(node)node.dataset.experienceRecords=String(result.chain.records.length);
       window.dispatchEvent(new CustomEvent('beastbox:zeref-experience-updated',{detail:{
        identity:experienceId,origin:'live_browser',records:result.chain.records.length,head:result.chain.head
       }}));
      }
     }else{
      experienceChain.current={ok:false,reason:result.reason,identity:experienceId};
      const node=root.current;if(node)node.dataset.experienceStore=result.reason;
     }
    }catch{
     experienceChain.current={ok:false,reason:'storage_error',identity:experienceId};
     const node=root.current;if(node)node.dataset.experienceStore='storage_error';
    }
   }
   if(ev.type==='arrive'){setPocketPlace({name:String(ev.name),kind:String(ev.kind)});recordArrival(journalId,String(ev.name));}
   else if(ev.type==='decide'||ev.type==='blocked'||ev.type==='came'){const node=root.current;if(node){node.dataset.pocketGoal=String(ev.goal||(ev.type==='came'?'come':node.dataset.pocketGoal||''));if(ev.type==='blocked')node.dataset.lastBlocked=String(ev.cell);}}
   else if(ev.type==='combo')recordCombo(journalId,{key:String(ev.key),name:String(ev.name)});
  }
 }:null,[rig,pocket,guide,diaryStage,savedStage,journalId]);
 useEffect(()=>{
  const onDiary=(e:Event)=>{const st=Number((e as CustomEvent).detail?.stage);if(st>=1&&st<=5)setDiaryStage(st);};
  window.addEventListener('beastbox:zeref-diary',onDiary);
  // World links: the fresh Rigetti SIMULATED spark numbers (0..1) are exposed on the habitat node for styles/rigs; absent when the spark is stale.
  const onLive=(e:Event)=>{const node=root.current;const d=(e as CustomEvent).detail?.drive;if(!node)return;
   if(d&&typeof d.tick==='number'){node.dataset.sparkTick=String(d.tick);node.dataset.sparkLabel='SIMULATED';for(const k of ['p0','p1','p2','odd','entropy'])node.style.setProperty('--spark-'+k,String(d[k]));}
   else{delete node.dataset.sparkTick;delete node.dataset.sparkLabel;for(const k of ['p0','p1','p2','odd','entropy'])node.style.removeProperty('--spark-'+k);}};
  window.addEventListener('beastbox:world-live',onLive);
  return()=>{window.removeEventListener('beastbox:zeref-diary',onDiary);window.removeEventListener('beastbox:world-live',onLive);};
 },[]);
 useEffect(()=>{if(rig)recordCare(journalId,'visits');},[rig,journalId]);
 const cue=useCallback((c:string)=>{if(rig)window.dispatchEvent(new CustomEvent('beastbox:rig-cue',{detail:{channel:'habitat',cue:c}}));},[rig]);


 useEffect(()=>{
  const node=root.current;
  if(!node||typeof IntersectionObserver!=='function')return;
  const io=new IntersectionObserver(entries=>setVisible(entries.some(e=>e.isIntersecting)),{threshold:.05});
  io.observe(node);
  const onVis=()=>setVisible(!document.hidden&&node.getBoundingClientRect().bottom>0);
  document.addEventListener('visibilitychange',onVis);
  return()=>{io.disconnect();document.removeEventListener('visibilitychange',onVis);};
 },[]);

 // Continuous seeded roam: the sprite wanders its own figure inside the habitat.
 useEffect(()=>{
  const node=root.current;
  if(!node||!moveset||!visible)return;
  if(core&&!pocket){
   const rect=node.getBoundingClientRect(),p=core.position;
   const x=reduced?0:(p.x-.5)*rect.width*.5,y=reduced?0:(p.y-.5)*rect.height*.25;
   node.style.setProperty('--roam-x',x.toFixed(1)+'px');node.style.setProperty('--roam-y',y.toFixed(1)+'px');
   node.style.setProperty('--roam-face',String(x<roamPos.current.x?-1:1));roamPos.current={x,y};return;
  }
  if(reduced&&!pocket){node.style.setProperty('--roam-x','0px');node.style.setProperty('--roam-y','0px');roamPos.current={x:0,y:0};return;}
  if(pocket)return; // the rig's pocket driver moves the beast (see rigDriver.onPocket)
  let frame=0,clock=0,last=performance.now();
  const loop=(now:number)=>{
   // The beast plants its feet while it attacks, then keeps wandering its seeded path.
   if(!busy.current)clock+=Math.min(.1,(now-last)/1000);
   last=now;
   const rect=node.getBoundingClientRect();
   const p=roamAt(moveset,clock);
   const x=p.x*rect.width*.26,y=p.y*rect.height*.16;
   roamPos.current={x,y};
   node.style.setProperty('--roam-x',x.toFixed(1)+'px');
   node.style.setProperty('--roam-y',y.toFixed(1)+'px');
   node.style.setProperty('--roam-face',String(p.facing));
   frame=requestAnimationFrame(loop);
  };
  frame=requestAnimationFrame(loop);
  return()=>cancelAnimationFrame(frame);
 },[moveset,visible,reduced,core,pocket]);

 // Shared music + SFX engine: silent until a user gesture, behind the limiter, honours the Spark mute.
 const {audio:music,state:musicState}=useBeastAudio();
 const ensureAudio=useCallback(async()=>{
  music.unlock();
  return music.output();
 },[music]);

 // WebAudio roar: a swept, formant-filtered sawtooth plus a noise breath and an impact thump.
 const roar=useCallback(async(move:Move)=>{
  if(!soundRef.current||!genome)return;
  const output=await ensureAudio();
  if(!output)return;
  const ac=output.ctx as BaseAudioContext;
  const spec=roarFor(genome,move);
  const t0=ac.currentTime+.02,charge=move.chargeMs/1000,dur=spec.seconds;
  const out=ac.createGain();out.gain.value=.9;out.connect(output.dest as AudioNode);
  const osc=ac.createOscillator();osc.type='sawtooth';
  osc.frequency.setValueAtTime(spec.startHz*.7,t0);
  osc.frequency.exponentialRampToValueAtTime(spec.startHz,t0+charge*.8);
  osc.frequency.exponentialRampToValueAtTime(spec.peakHz,t0+charge+.08);
  osc.frequency.exponentialRampToValueAtTime(Math.max(40,spec.endHz),t0+charge+dur);
  const band=ac.createBiquadFilter();band.type='bandpass';band.frequency.value=spec.formantHz;band.Q.value=1.4;
  const low=ac.createBiquadFilter();low.type='lowpass';low.frequency.value=2600;
  const env=ac.createGain();
  env.gain.setValueAtTime(.0001,t0);
  env.gain.exponentialRampToValueAtTime(spec.gain*.25,t0+charge*.9);
  env.gain.exponentialRampToValueAtTime(spec.gain,t0+charge+.05);
  env.gain.exponentialRampToValueAtTime(.0001,t0+charge+dur);
  osc.connect(band);band.connect(low);osc.connect(low);low.connect(env);env.connect(out);
  osc.start(t0);osc.stop(t0+charge+dur+.05);
  const len=Math.floor(ac.sampleRate*(dur+.1));
  const buffer=ac.createBuffer(1,len,ac.sampleRate);const data=buffer.getChannelData(0);
  const rnd=lcg(move.counter*7919+17);
  for(let i=0;i<len;i++)data[i]=(rnd()*2-1)*(1-i/len);
  const noise=ac.createBufferSource();noise.buffer=buffer;
  const nf=ac.createBiquadFilter();nf.type='lowpass';nf.frequency.value=move.style==='quake'?700:1800;
  const ng=ac.createGain();ng.gain.value=spec.noise*spec.gain*.6;
  noise.connect(nf);nf.connect(ng);ng.connect(out);noise.start(t0+charge);
  const thump=ac.createOscillator();thump.type='sine';
  thump.frequency.setValueAtTime(120,t0+charge+.05);thump.frequency.exponentialRampToValueAtTime(38,t0+charge+.45);
  const tg=ac.createGain();tg.gain.setValueAtTime(.0001,t0+charge);tg.gain.exponentialRampToValueAtTime(.7*spec.gain,t0+charge+.07);tg.gain.exponentialRampToValueAtTime(.0001,t0+charge+.5);
  thump.connect(tg);tg.connect(out);thump.start(t0+charge);thump.stop(t0+charge+.55);
 },[genome,ensureAudio]);

 const spriteCenter=useCallback(()=>{
  const node=root.current;
  const sprite=node?.querySelector('[data-spark-beast="true"] [data-beast-sprite]') as HTMLElement|null;
  if(!node)return{x:0,y:0};
  const box=node.getBoundingClientRect();
  if(!sprite)return{x:box.width/2,y:box.height/2};
  const r=sprite.getBoundingClientRect();
  return{x:r.left-box.left+r.width/2,y:r.top-box.top+r.height*.52};
 },[]);

 const attack=useCallback((trigger:'tap'|'timer'|'chat')=>{
  if(!moveset||busy.current)return;
  const move=pickAttack(moveset,counter.current++,trigger);
  if(!move)return;
  busy.current=true;
  cue('charge');
  setToast({text:`${name} used ${move.name}!`,crit:move.crit,id:move.counter});
  void roar(move);
  if(soundRef.current)music.attack(move,{element:moveset.element,seedKey:moveset.key});
  if(soundRef.current&&move.counter%2===0)window.dispatchEvent(new CustomEvent('beastbox:spark-chirp',{detail:{channel:'habitat',intensity:.9}}));
  const node=root.current;
  if(reduced||!node){
   // Reduced motion: no roaming, shake or flying particles, just a soft glow and the move name.
   node?.animate?.([{opacity:1},{opacity:.82},{opacity:1}],{duration:500});
   window.setTimeout(()=>{busy.current=false;},900);
   return;
  }
  const box=node.getBoundingClientRect();
  const from=spriteCenter();
  const side=from.x<box.width/2?1:-1;
  const to={x:Math.max(box.width*.12,Math.min(box.width*.88,from.x+side*box.width*(.3+((move.counter*37)%20)/100))),y:Math.max(box.height*.2,Math.min(box.height*.8,from.y-box.height*.12+((move.counter*53)%25)/100*box.height))};
  fx.current={move,start:performance.now(),from,to,particles:[],struck:false,seed:move.counter*2654435761};
  setPhase('charge');
 },[moveset,name,roar,reduced,spriteCenter,cue]);

 // Effects renderer: charge-up, strike (beam / slash / burst / quake), impact particles, shake and hit flash.
 useEffect(()=>{
  if(phase==='idle')return;
  const canvas=fxCanvas.current,node=root.current,current=fx.current;
  if(!canvas||!node||!current)return;
  const ctx=canvas.getContext('2d');
  if(!ctx)return;
  const dpr=Math.min(2,window.devicePixelRatio||1);
  const box=node.getBoundingClientRect();
  canvas.width=Math.round(box.width*dpr);canvas.height=Math.round(box.height*dpr);
  ctx.setTransform(dpr,0,0,dpr,0,0);
  const {move,from,to}=current;
  const rnd=lcg(current.seed);
  const habitat=node.parentElement;
  let frame=0;
  const spawn=(x:number,y:number,count:number,speed:number,hue:number)=>{
   for(let i=0;i<count;i++){
    const a=rnd()*Math.PI*2,v=speed*(.35+rnd());
    current.particles.push({x,y,vx:Math.cos(a)*v,vy:Math.sin(a)*v,life:0,max:.5+rnd()*.6,size:1.5+rnd()*3.5,hue:hue+(rnd()-.5)*30});
   }
  };
  let last=performance.now();
  const loop=(now:number)=>{
   const dt=Math.min(.05,(now-last)/1000);last=now;
   const t=now-current.start;
   const charge=move.chargeMs,strike=move.strikeMs;
   ctx.clearRect(0,0,box.width,box.height);
   ctx.globalCompositeOperation='lighter';
   const c=`hsl(${move.hue} 100% 62%)`,glow=`hsl(${move.accentHue} 100% 70%)`;
   if(t<charge){
    // Charge-up: a tightening ring and inward sparks around the sprite.
    const k=t/charge;
    ctx.strokeStyle=c;ctx.lineWidth=2+k*4;ctx.shadowColor=c;ctx.shadowBlur=18;
    ctx.beginPath();ctx.arc(from.x,from.y,70-k*42,0,Math.PI*2);ctx.stroke();
    const halo=ctx.createRadialGradient(from.x,from.y,0,from.x,from.y,24+k*30);
    halo.addColorStop(0,`hsla(${move.accentHue} 100% 75% / ${.15+k*.3})`);halo.addColorStop(1,'transparent');
    ctx.fillStyle=halo;ctx.beginPath();ctx.arc(from.x,from.y,24+k*30,0,Math.PI*2);ctx.fill();
    // Target lock: a spinning reticle where the strike will land.
    ctx.strokeStyle=glow;ctx.lineWidth=1.5;ctx.globalAlpha=.4+k*.5;
    for(let i=0;i<4;i++){const a=t/300+i*Math.PI/2;ctx.beginPath();ctx.arc(to.x,to.y,16+(1-k)*14,a,a+.9);ctx.stroke();}
    ctx.globalAlpha=1;
    if(rnd()<.8){const a=rnd()*Math.PI*2,r=80+rnd()*40;current.particles.push({x:from.x+Math.cos(a)*r,y:from.y+Math.sin(a)*r,vx:-Math.cos(a)*r*2.2,vy:-Math.sin(a)*r*2.2,life:0,max:.4,size:2+rnd()*2,hue:move.hue});}
    node.style.setProperty('--charge',String(1+k*.12));
   }else if(t<charge+strike){
    const k=(t-charge)/strike;
    node.style.setProperty('--charge','1');
    if(!current.struck){
     current.struck=true;
     setPhase('strike');
     spawn(to.x,to.y,move.particles,260,move.hue);
     spawn(from.x,from.y,Math.round(move.particles/2),140,move.accentHue);
     habitat?.animate?.(Array.from({length:8},(_,i)=>({translate:`${(i%2?1:-1)*move.shake*(1-i/8)}px ${((i*3)%2?-1:1)*move.shake*.6*(1-i/8)}px`})).concat([{translate:'0 0'}]),{duration:380,easing:'ease-out'});
     flash.current?.animate?.([{opacity:0},{opacity:move.crit?.9:.65},{opacity:0}],{duration:260});
     cue('strike');
     node.querySelector('[data-spark-beast="true"] [data-beast-sprite]')?.animate?.([{filter:'brightness(1)'},{filter:'brightness(2.6) saturate(1.6)'},{filter:'brightness(1)'}],{duration:220});
    }
    ctx.shadowColor=c;ctx.shadowBlur=24;
    if(move.style==='beam'){
     const w=move.width*(1.2-Math.abs(k-.35))*2.2;
     const g=ctx.createLinearGradient(from.x,from.y,to.x,to.y);g.addColorStop(0,glow);g.addColorStop(1,c);
     ctx.strokeStyle=g;ctx.lineCap='round';ctx.lineWidth=Math.max(1,w);
     ctx.beginPath();ctx.moveTo(from.x,from.y);ctx.lineTo(to.x,to.y);ctx.stroke();
     ctx.strokeStyle='#fff';ctx.lineWidth=Math.max(1,w*.35);ctx.beginPath();ctx.moveTo(from.x,from.y);ctx.lineTo(to.x,to.y);ctx.stroke();
    }else if(move.style==='slash'){
     for(let i=0;i<3;i++){
      const kk=Math.max(0,Math.min(1,k*2.2-i*.25));if(kk<=0)continue;
      const r=46+i*10,a0=-2.4+i*.5;
      ctx.strokeStyle=i===1?'#fff':c;ctx.lineWidth=(move.width*.7)*(1-kk*.6);
      ctx.beginPath();ctx.arc(to.x,to.y,r,a0,a0+kk*2.2);ctx.stroke();
     }
    }else if(move.style==='burst'){
     ctx.strokeStyle=c;ctx.lineWidth=move.width*.6*(1-k);
     ctx.beginPath();ctx.arc(to.x,to.y,10+k*90,0,Math.PI*2);ctx.stroke();
     ctx.strokeStyle=glow;ctx.beginPath();ctx.arc(from.x,from.y,10+k*60,0,Math.PI*2);ctx.stroke();
    }else{
     for(let i=0;i<3;i++){
      const kk=Math.max(0,k-i*.15);
      ctx.strokeStyle=i%2?glow:c;ctx.lineWidth=move.width*.5*(1-kk);
      ctx.beginPath();ctx.ellipse(from.x,from.y+30,20+kk*box.width*.45,6+kk*box.height*.12,0,0,Math.PI*2);ctx.stroke();
     }
    }
    // Impact star at the target.
    const star=(1-k)*(18+move.width*2);
    ctx.fillStyle='#fff';ctx.shadowColor=c;ctx.shadowBlur=30;
    ctx.beginPath();for(let i=0;i<8;i++){const a=i*Math.PI/4+k,r=i%2?star*.35:star;ctx.lineTo(to.x+Math.cos(a)*r,to.y+Math.sin(a)*r);}ctx.closePath();ctx.fill();
    if(k>.3&&rnd()<.35)spawn(to.x,to.y,4,180,move.accentHue);
   }
   // Particles live through charge, strike and the fade that follows.
   ctx.shadowBlur=8;
   for(const p of current.particles){
    p.life+=dt;p.x+=p.vx*dt;p.y+=p.vy*dt;p.vx*=.96;p.vy=p.vy*.96+30*dt;
    const a=Math.max(0,1-p.life/p.max);if(a<=0)continue;
    ctx.globalAlpha=a;ctx.fillStyle=`hsl(${p.hue} 100% 66%)`;ctx.shadowColor=ctx.fillStyle;
    ctx.beginPath();ctx.arc(p.x,p.y,p.size*(.6+a*.6),0,Math.PI*2);ctx.fill();
   }
   ctx.globalAlpha=1;
   current.particles=current.particles.filter(p=>p.life<p.max);
   if(t<charge+strike+700){frame=requestAnimationFrame(loop);return;}
   ctx.clearRect(0,0,box.width,box.height);
   node.style.setProperty('--charge','1');
   fx.current=null;busy.current=false;setPhase('idle');
  };
  frame=requestAnimationFrame(loop);
  return()=>cancelAnimationFrame(frame);
 },[phase==='idle']);// eslint-disable-line react-hooks/exhaustive-deps

 // Self-started attacks on a seeded timer while the habitat is on screen.
 useEffect(()=>{
  if(!moveset||!visible||reduced||core)return;
  let timer=0;
  const arm=()=>{timer=window.setTimeout(()=>{attack('timer');arm();},nextAttackDelay(moveset,counter.current));};
  timer=window.setTimeout(()=>{attack('timer');arm();},1800);
  return()=>window.clearTimeout(timer);
 },[moveset,visible,reduced,attack,Boolean(core)]);

 // Chat events: a new line in the shared care chat, or an explicit beastbox:beast-chat event.
 const chatCount=Array.isArray(session?.chat)?session.chat.length:0;
 const lastChat=useRef<number|null>(null);
 useEffect(()=>{
  if(lastChat.current!==null&&chatCount>lastChat.current)attack('chat');
  lastChat.current=chatCount;
 },[chatCount,attack]);
 useEffect(()=>{
  const onChat=()=>attack('chat');
  window.addEventListener('beastbox:beast-chat',onChat);
  return()=>window.removeEventListener('beastbox:beast-chat',onChat);
 },[attack]);

 // Idle voice: an occasional chirp in the beast's own generated voice once sound is on.
 useEffect(()=>{
  if(!sound||!visible||core)return;
  const clock=window.setInterval(()=>{if(!busy.current)window.dispatchEvent(new CustomEvent('beastbox:spark-chirp',{detail:{channel:'habitat',intensity:.55}}));},9000);
  return()=>window.clearInterval(clock);
 },[sound,visible,Boolean(core)]);

 useEffect(()=>{
  if(!toast)return;
  const id=window.setTimeout(()=>setToast(null),1800);
  return()=>window.clearTimeout(id);
 },[toast]);

 // The site-wide Spark mute (beastbox:spark-mute) also silences the habitat beast.
 useEffect(()=>{
  const mute=()=>{soundRef.current=false;userMuted.current=true;setSound(false);};
  window.addEventListener('beastbox:spark-mute',mute);
  return()=>window.removeEventListener('beastbox:spark-mute',mute);
 },[]);

 function setSoundOn(next:boolean){
  soundRef.current=next;setSound(next);
  if(next){music.sparkUnmute();void ensureAudio();}
 }

 // Seeded habitat theme: plays while this cage's Sound toggle is on (after a gesture), battle layer during attacks.
 useEffect(()=>{
  if(!moveset)return;
  music.setScene({id:'habitat',seedKey:moveset.key,element:moveset.element,temperament:moveset.temperament,enabled:sound&&visible});
 },[music,moveset,sound,visible]);
 useEffect(()=>()=>music.clearScene('habitat'),[music]);

 useEffect(()=>{if(sound&&visible&&['play','listen'].includes(core?.lastAction)&&!document.hidden)window.dispatchEvent(new CustomEvent('beastbox:spark-chirp',{detail:{channel:'habitat',intensity:.4}}));},[core?.tick,sound,visible]);

 // Level-up fanfare when the shared care save reaches a new stage.
 const stageNow=Number(session?.beast?.stage)||0;
 const lastStage=useRef<number|null>(null);
 useEffect(()=>{
  if(lastStage.current!==null&&stageNow>lastStage.current&&soundRef.current)music.sfx('levelup',{element:moveset?.element,seedKey:moveset?.key});
  lastStage.current=stageNow;
 },[stageNow,music,moveset]);
 function onTap(){
  // Browser autoplay rules: the first tap is the user gesture that wakes the voice.
  if(!soundRef.current&&!userMuted.current)setSoundOn(true);
  if(core)void change(draft=>{careAction(draft,'spark');});
  if(rig){recordCare(journalId,'taps');cue('tap');}
  if(pocket)callBeast(pocket); // tapped: it comes over to you
  attack('tap');
 }

  return <div ref={root} className={styles.arena} data-beast-arena="true" data-phase={phase}
   data-rig={rig?'true':'false'} data-pocket-place={pocketPlace?.name||''} data-pocket-poi-kind={pocketPlace?.kind||''}
   data-behavior-action={core?.lastAction||'visual-preview'} data-attack-style={fx.current?.move.style||'none'} data-reduced-motion={reduced} data-sound={sound?'on':'off'}>
  {pocket?<div className={styles.pois} aria-hidden="true">{pocket.pois.map((poi:any)=><span key={poi.id} className={styles.poi} data-poi-kind={poi.kind}
    data-active={pocketPlace?.name===poi.name?'true':undefined}
    style={{left:`calc(var(--feet-x,50%) + ${(poi.x*30).toFixed(1)}%)`,top:`calc(var(--feet-y,62%) + ${(poi.y*16).toFixed(1)}%)`}}><i/></span>)}</div>:null}
  <SparkBeastCompanion profile={profile} fallbackLook={fallbackLook} state={state} audioChannel="habitat"
   onGenome={onGenome} label={label} rig={rig} rigDriver={rigDriver} preferSavedBeast={preferSavedBeast}/>
  <canvas ref={fxCanvas} className={styles.fx} aria-hidden="true"/>
  <div ref={flash} className={styles.flash} aria-hidden="true"/>
  <button type="button" className={styles.hit} onClick={onTap} disabled={!moveset}
   aria-label={`Tap ${name} to attack`}/>
  <div className={styles.tools} data-tools-open={toolsOpen?'true':'false'}>
   <button type="button" className={styles.tool+' '+styles.toolsToggle} aria-expanded={toolsOpen} aria-label={toolsOpen?'Hide controls':'Show controls'} onClick={()=>setToolsOpen(v=>!v)}>{toolsOpen?'–':'⋯'}</button>
   <button type="button" className={styles.tool+' '+styles.soundTool} aria-pressed={sound}
    aria-label={sound?'Mute the habitat beast':'Turn on the habitat beast sound'}
    onClick={()=>{const next=!sound;userMuted.current=!next;setSoundOn(next);}}>
    {sound?<Volume2 size={14}/>:<VolumeX size={14}/>}<span>{sound?'Sound on':'Sound off'}</span>
   </button>
   <button type="button" className={styles.tool} onClick={onTap} disabled={!moveset} aria-label="Make the beast attack">
    <Zap size={14}/><span>Attack</span>
   </button>
   {pocket?<button type="button" className={styles.tool} aria-label={`Call ${name} over`} onClick={()=>{callBeast(pocket);recordCare(journalId,'taps');}}>
    <Hand size={14}/><span>Call</span>
   </button>:null}
   <button type="button" className={styles.tool+' '+styles.soundTool} aria-pressed={musicState.musicOn}
    aria-label={musicState.musicOn?'Turn the beast music off':'Turn the beast music on'}
    onClick={()=>{music.unlock();music.setMusic(!musicState.musicOn);}}>
    <Music size={14}/><span>{musicState.musicOn?'Music on':'Music off'}</span>
   </button>
   <label className={styles.volume+' '+styles.soundTool}>
    <span className={styles.sr}>Beast music volume</span>
    <input type="range" min={0} max={100} step={5} value={Math.round(musicState.volume*100)}
     aria-label="Beast music volume" onChange={e=>music.setVolume(Number(e.target.value)/100)}/>
   </label>
  </div>
  <p className={styles.toast} role="status" aria-live="polite" data-move-toast="true" data-crit={toast?.crit?'true':undefined} key={toast?.id??'none'}>
   {toast?<><strong>{toast.text}</strong>{toast.crit?<em> Critical!</em>:null}<small>Seeded move · recorded IBM counts, no live quantum link</small></>:null}
  </p>
 </div>;
}
