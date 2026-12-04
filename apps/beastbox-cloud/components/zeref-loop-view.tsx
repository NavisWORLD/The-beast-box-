'use client';
import {useEffect,useRef,useState} from 'react';
import {createLoop,stepLoop,momentLine,LOOP_LABELS} from '../lib/loop/loop-chain.mjs';
type Moment={tick:number;text:string;label:string;provenance:string;hash:string};
/** The live loop replays the recorded origin-heart-derived 12D vector into every tick. Tick evolution is SIMULATED from RECORDED source features. */
export function ZerefLoopView(){
 const loop=useRef<ReturnType<typeof createLoop>|null>(null);
 const [tick,setTick]=useState(0),[moments,setMoments]=useState<Moment[]>([]),[err,setErr]=useState('');
 useEffect(()=>{
  let live=true,timer:ReturnType<typeof setInterval>|null=null;
  fetch('/spark/zeref-bio-spark.json').then(r=>r.json()).then(j=>{
   if(!live)return;
   if(j.creature_id!=='bb-deada969'||!Array.isArray(j.bio_vector_12)||j.bio_vector_12.length!==12)throw Error('Canonical origin-heart vector is missing or has the wrong identity.');
   const originVector=j.bio_vector_12.map((v:number)=>Number(v));
   if(originVector.some((v:number)=>!Number.isFinite(v)||v<0||v>1))throw Error('Origin-heart vector failed numeric validation.');
   const audio=j.audio_numbers?.enabled?{rms_mean:Number(j.audio_numbers.rms_mean)}:null;
   loop.current=createLoop({seed:j.heart_seed_latest?.heart_seed_sha256||j.heart_seed_v9_sha256,seedLabel:'latest recorded origin-heart IBM seed'});
   timer=setInterval(()=>{if(!loop.current)return;const cur=stepLoop(loop.current,{origin_vector:originVector,audio});loop.current=cur;setTick(cur.tick);setMoments([...cur.moments].reverse().slice(0,8));},1000);
  }).catch((e)=>setErr(e instanceof Error?e.message:'The recorded seed could not be loaded, so the loop is not running.'));
  return()=>{live=false;if(timer)clearInterval(timer);};
 },[]);
 return <section data-zeref-loop aria-live="polite">
  <p>Tick {tick} · sim second {tick}. Each tick carries Zeref&apos;s brain state, world state, previous hash, and the recorded origin-heart 12D vector into the next state. The source is RECORDED; its live computational replay is SIMULATED, not a fresh MEASURED pulse.</p>
  <small>{LOOP_LABELS.ibm_seed} · RECORDED origin-heart vector → SIMULATED live state · {LOOP_LABELS.placement}</small>
  {err?<p role="alert">{err}</p>:null}
  <ol>{moments.map(m=><li key={m.hash}>{momentLine(m as never)}</li>)}</ol>
 </section>;
}
