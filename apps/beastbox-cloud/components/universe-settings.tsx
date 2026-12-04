'use client';
import {useEffect,useState} from 'react';
import Link from 'next/link';
import {ArrowUpRight,AudioLines,BrainCircuit,Eye,LockKeyhole,Music2,Settings2,Sparkles,VolumeX} from 'lucide-react';
import UniverseRoomNav from './universe-room-nav';
import PrivateCosmosPanel from './private-cosmos-panel';
import SettingsFriendlyWrap from './settings-friendly-wrap';
import PixelBeast from './pixel-beast';
import {useBeastAudio} from './use-beast-audio';
import {useBeastSession} from './beast-session';
import {useUniverseMotion} from './use-universe-motion';
import {beastIdentity,shownName} from '../lib/companion/session.mjs';
import {DEFAULT_POCKET_3D,POCKET_3D_EVENT,POCKET_3D_KEY,readPocket3D,savePocket3D} from '../lib/companion/pocket-3d-settings.mjs';
import {loadOnyxxToggles,tapSightToggle,tapSoundToggle,onyxxNote,announceOnyxxOptIn,OPTIN_KEY} from '../lib/companion/onyxx-toggles.mjs';
import {readLook} from '../lib/look/look-mode';
import {presentationTier} from '../lib/look/tiers';
import {qualityLabel,writeTierOverride} from '../lib/universe/post-tiers.mjs';
import {publicBrainProvider} from '../lib/companion/public-brain-bay.mjs';
import styles from './universe-settings.module.css';

export default function UniverseSettings(){
 const {audio,state}=useBeastAudio();
 const {session}=useBeastSession();
 const motion=useUniverseMotion(),beast=session?.beast;
 const [notice,setNotice]=useState('');
 const [pocket3d,setPocket3d]=useState<{enabled:boolean;quality:string;neonWire?:boolean}>({...DEFAULT_POCKET_3D});
 const [pocketReady,setPocketReady]=useState(false);
 const [tier,setTier]=useState('MED');
 const [onyxx,setOnyxx]=useState({sight:false,sound:false});
 const [onyxxReady,setOnyxxReady]=useState(false);
 const [onyxxMsg,setOnyxxMsg]=useState('');
 useEffect(()=>{
  const sync=()=>{try{setPocket3d(readPocket3D(window.localStorage));}catch{setPocket3d({...DEFAULT_POCKET_3D});}};
  const changed=(event:StorageEvent)=>{if(event.key===POCKET_3D_KEY)sync();};
  sync();setPocketReady(true);window.addEventListener('storage',changed);
  const syncOnyxx=()=>{try{setOnyxx(loadOnyxxToggles(window.localStorage));}catch{setOnyxx({sight:false,sound:false});}};
  const onyxxChanged=(event:StorageEvent)=>{if(event.key===OPTIN_KEY)syncOnyxx();};
  syncOnyxx();setOnyxxReady(true);window.addEventListener('storage',onyxxChanged);
  const phone=matchMedia('(max-width: 820px)').matches||/iPhone|iPad|Android/.test(navigator.userAgent);
  try{readLook(window.localStorage);}catch{} /* Park is the one look; this clears a look saved by the old chooser */
  try{setTier(presentationTier(window.localStorage,{phone,cores:navigator.hardwareConcurrency,memoryGB:(navigator as {deviceMemory?:number}).deviceMemory,reducedMotion:matchMedia('(prefers-reduced-motion: reduce)').matches}));}catch{setTier(phone?'MED':'HIGH');}
  return()=>{window.removeEventListener('storage',changed);window.removeEventListener('storage',onyxxChanged);};
 },[]);
 function changeTier(next:string){
  try{writeTierOverride(window.localStorage,next);setTier(next);setNotice('Quality saved on this device. The world itself is unchanged.');}
  catch{setNotice('Quality could not be saved. Nothing in the world was changed.');}
 }
 function changePocket3D(next:{enabled:boolean;quality:string;neonWire?:boolean}){
  try{
   const saved=savePocket3D(window.localStorage,next);
   setPocket3d(saved);window.dispatchEvent(new Event(POCKET_3D_EVENT));
   setNotice('3D scenery preference saved on this device. Your Beast and game saves are unchanged.');
  }catch{setNotice('3D preference could not be saved; no creature or game state was changed.');}
 }
 function changeSight(){
  try{const next=tapSightToggle(onyxx,window.localStorage);setOnyxx({sight:next.sight,sound:next.sound});announceOnyxxOptIn(next);setOnyxxMsg(next.sight?'Sight is on. Zeref learns from camera numbers only, and you can turn it off any time.':'Sight is off. The camera feed stops at once.');}
  catch{setOnyxxMsg('Sight choice could not be saved. Nothing was changed.');}
 }
 function changeSound(){
  try{const next=tapSoundToggle(onyxx,window.localStorage);setOnyxx({sight:next.sight,sound:next.sound});announceOnyxxOptIn(next);setOnyxxMsg(next.sound?'Sound is on. Zeref learns from microphone numbers only, and you can turn it off any time.':'Sound is off. The microphone feed stops at once.');}
  catch{setOnyxxMsg('Sound choice could not be saved. Nothing was changed.');}
 }
 const volume=Math.round(state.volume*100);
 function mute(){
  if(state.sparkMuted){audio.sparkUnmute();audio.unlock();window.dispatchEvent(new Event('beastbox:spark-unmute'));}
  else{audio.sparkMute();window.dispatchEvent(new Event('beastbox:spark-mute'));}
 }
 function setMotion(){
  const saved=motion.save(!motion.preference);
  setNotice(saved?'Motion preference saved on this device.':'Motion changed for this visit. This browser could not save the preference.');
 }
 return <main className={styles.room} data-reduced-motion={motion.reduced}>
  <UniverseRoomNav current="/settings"/>
  <section className={styles.intro}>
   <p className={styles.eyebrow}><Settings2 size={14} aria-hidden="true"/> MAKE THE UNIVERSE YOURS</p>
   <h1>A little quieter.<br/><em>A little calmer.</em></h1>
   <p>Simple controls for the whole website. Your Beast keeps its identity and story.</p>
  </section>
  <div className={styles.layout}>
   <div className={styles.controls}><SettingsFriendlyWrap summary="CLOUD MEMORY (OPTIONAL)"><PrivateCosmosPanel/></SettingsFriendlyWrap>
    <section className={styles.panel} aria-labelledby="sound-title">
     <div className={styles.sectionLabel}><span>01 / SOUND</span><AudioLines size={20} aria-hidden="true"/></div>
     <h2 id="sound-title">Set the atmosphere.</h2>
     <div className={styles.settingRow}><div className={styles.icon}><VolumeX size={19} aria-hidden="true"/></div><div><h3 id="mute-label">Mute website sound</h3><p>Music, creature sounds and website effects.</p></div><button type="button" role="switch" aria-checked={state.sparkMuted} aria-labelledby="mute-label" className={styles.toggle} onClick={mute}><span/></button></div>
     <div className={styles.settingRow}><div className={styles.icon}><Music2 size={19} aria-hidden="true"/></div><div><h3 id="music-label">Background music</h3><p>Keep the soundtrack on when sound is enabled.</p></div><button type="button" role="switch" aria-checked={state.musicOn} aria-labelledby="music-label" className={styles.toggle} onClick={()=>audio.setMusic(!state.musicOn)}><span/></button></div>
     <div className={styles.volume}><label htmlFor="website-volume">Website volume <output htmlFor="website-volume">{volume}%</output></label><input id="website-volume" type="range" min={0} max={100} step={1} value={volume} onChange={event=>audio.setVolume(Number(event.target.value)/100)}/><div aria-hidden="true"><span>SOFT</span><span>FULL</span></div></div>
     <p className={styles.hint}>Sound begins after your tap. The native Game Boy cartridge has its own sound switch.</p>
    </section>
    <section className={styles.panel} aria-labelledby="motion-title">
     <div className={styles.sectionLabel}><span>02 / MOTION</span><Sparkles size={20} aria-hidden="true"/></div>
     <h2 id="motion-title">Let things settle.</h2>
     <div className={styles.settingRow}><div className={styles.icon}><Eye size={19} aria-hidden="true"/></div><div><h3 id="motion-label">Reduce motion</h3><p>{motion.systemReduced?'Your operating system requests reduced motion.':'Keep the creature and room effects still.'}</p></div><button type="button" role="switch" aria-checked={motion.reduced} aria-labelledby="motion-label" className={styles.toggle} onClick={setMotion} disabled={motion.systemReduced}><span/></button></div>
     <p className={styles.hint}>Your operating system preference is always respected. This setting is saved on this device.</p>
     {notice&&<p className={styles.status} role="status">{notice}</p>}
    </section>
    <section className={styles.panel} aria-labelledby="pocket-3d-title">
     <div className={styles.sectionLabel}><span>03 / 3D WORLD</span><Eye size={20} aria-hidden="true"/></div>
     <h2 id="pocket-3d-title">Dimensional scenery.</h2>
     <div className={styles.settingRow}>
      <div className={styles.icon}><Sparkles size={19} aria-hidden="true"/></div>
      <div><h3 id="pocket-3d-label">Three.js pocket scenery</h3><p>Turn the 3D background on or off. Your original creature sprite, care, audio and native cartridge remain intact.</p></div>
      <button type="button" role="switch" aria-checked={pocket3d.enabled} aria-labelledby="pocket-3d-label" className={styles.toggle} disabled={!pocketReady} onClick={()=>changePocket3D({...pocket3d,enabled:!pocket3d.enabled})}><span/></button>
     </div>
     <div className={styles.settingRow}>
      <div className={styles.icon}><Sparkles size={19} aria-hidden="true"/></div>
      <div><h3 id="pocket-3d-neon-label">Neon wireframe</h3><p>Glowing line overlay on creatures and worlds.</p></div>
      <button type="button" role="switch" aria-checked={pocket3d.neonWire!==false} aria-labelledby="pocket-3d-neon-label" className={styles.toggle} disabled={!pocketReady||!pocket3d.enabled} onClick={()=>changePocket3D({...pocket3d,neonWire:pocket3d.neonWire===false})}><span/></button>
     </div>
     <div className={styles.volume}>
      <label htmlFor="pocket-3d-quality">3D rendering quality</label>
      <select id="pocket-3d-quality" className={styles.qualitySelect} value={pocket3d.quality} aria-busy={!pocketReady||undefined} onChange={event=>changePocket3D({...pocket3d,quality:event.target.value})} disabled={!pocketReady||!pocket3d.enabled}>
       <option value="auto">Auto · adapts on mobile</option>
       <option value="low">Low · fewer effects</option>
       <option value="high">High · detailed scenery</option>
      </select>
     </div>
     <div className={styles.volume}>
      <span id="world-look">Look</span>
      <p data-look-park>Park: bright sky, meadow, water and haze, on every device. Phones and slower machines get a lighter version.</p>
     </div>
     <div className={styles.volume}>
      <label htmlFor="world-quality">World quality</label>
      <select id="world-quality" data-quality-choice className={styles.qualitySelect} value={tier} onChange={event=>changeTier(event.target.value)}>
       {(['LOW','MED','HIGH','GOD'] as const).map(name=><option key={name} value={name}>{qualityLabel(name)}</option>)}
      </select>
     </div>
     <p className={styles.hint} data-phone-quality>Phones open at MED. Classic stays available, and the 2D seeded land stays available when WebGL is unavailable. Reduced motion holds the Genesis waves, haze and sky still.</p>
     <p className={styles.hint}>Your system reduced-motion choice always takes priority. These are local visual settings, not quantum or model settings, and they do not modify the native Game Boy ROM.</p>
     <div className={styles.advancedLinks}><Link prefetch={false} href="/beast-cage#habitat"><Eye size={18} aria-hidden="true"/><span><strong>Open 3D Beast Cage</strong><small>Drag, pinch or use the arrow keys to orbit the existing world.</small></span><ArrowUpRight size={16} aria-hidden="true"/></Link><Link prefetch={false} href="/beast-cage/turntable"><Sparkles size={18} aria-hidden="true"/><span><strong>Open original 3D turntable</strong><small>The existing Cursor-era character mesh and camera presets.</small></span><ArrowUpRight size={16} aria-hidden="true"/></Link></div>
    </section>
    <section className={styles.panel} aria-labelledby="onyxx-title">
     <div className={styles.sectionLabel}><span>04 / ONYXX SENSES</span><Eye size={20} aria-hidden="true"/></div>
     <h2 id="onyxx-title">Let Zeref see and hear.</h2>
     <div className={styles.settingRow}><div className={styles.icon}><Eye size={19} aria-hidden="true"/></div><div><h3 id="onyxx-sight-label">Browser sight</h3><p>Your camera, read on this device into brightness, colour, motion and gaze numbers.</p></div><button type="button" role="switch" aria-checked={onyxx.sight} aria-labelledby="onyxx-sight-label" className={styles.toggle} disabled={!onyxxReady} onClick={changeSight}><span/></button></div>
     {onyxx.sight&&<p className={styles.hint}>{onyxxNote('sight',true)}</p>}
     <div className={styles.settingRow}><div className={styles.icon}><AudioLines size={19} aria-hidden="true"/></div><div><h3 id="onyxx-sound-label">Browser sound</h3><p>Your microphone, read on this device into loudness and pitch numbers.</p></div><button type="button" role="switch" aria-checked={onyxx.sound} aria-labelledby="onyxx-sound-label" className={styles.toggle} disabled={!onyxxReady} onClick={changeSound}><span/></button></div>
     {onyxx.sound&&<p className={styles.hint}>{onyxxNote('sound',true)}</p>}
     {onyxxMsg&&<p className={styles.status} role="status">{onyxxMsg}</p>}
     <p className={styles.hint}>Both are off until you turn them on. Only numbers leave this device. No image or audio is saved or sent. Your choice is saved on this device and survives a reload.</p>
    </section>
    <details className={styles.advanced}>
     <summary>Advanced rooms <span>OPEN WHEN YOU NEED THEM</span></summary>
     <div className={styles.advancedLinks}>
      <Link prefetch={false} href="/brain-bay"><BrainCircuit size={20} aria-hidden="true"/><span><strong>Brain Bay</strong><small>Choose pattern, guest or explicit local Ollama.</small></span><ArrowUpRight size={16} aria-hidden="true"/></Link>
      <Link prefetch={false} href="/workspace"><BrainCircuit size={20} aria-hidden="true"/><span><strong>Workshop</strong><small>All models and teachers: RAWRPHØS home brain, Ollama, Hugging Face, PHOS/SAMGO, with honesty labels.</small></span></Link>
      <Link prefetch={false} href="/beast-cage/talk"><Eye size={20} aria-hidden="true"/><span><strong>Sensors &amp; conversation</strong><small>Open the explicit camera and microphone controls.</small></span><ArrowUpRight size={16} aria-hidden="true"/></Link>
      <Link prefetch={false} href="/workspace#settings"><LockKeyhole size={20} aria-hidden="true"/><span><strong>Owner Workshop</strong><small>Existing credentials, provider and device controls.</small></span><ArrowUpRight size={16} aria-hidden="true"/></Link>
     </div>
    </details>
   </div>
   <aside className={styles.side}>
    <section className={styles.beastCard} aria-label="The same Beast">
     <div className={styles.sectionLabel}><span>YOUR COMPANION</span><span className={styles.localTag}>LOCAL</span></div>
     <div className={styles.portrait} data-motion={motion.reduced?'reduced':'full'}>{beast?.genome?<PixelBeast genome={beast.genome} publicSpark={Boolean(beast.qbeast)} stage={beast.qbeast?beast.nativeStage||1:beast.stage||1} reduced={motion.reduced} label={`${shownName(beast)}, your selected Beast`}/>:<Sparkles size={70} strokeWidth={1} aria-hidden="true"/>}</div>
     <h2>{beast?shownName(beast):'Your Beast belongs here'}</h2>
     {beast?<><code title={beastIdentity(beast)||''}>{beastIdentity(beast)}</code><p>One shared local session across your rooms.</p><span className={styles.provider}>Brain choice · {publicBrainProvider(session)==='local-mind'?'On-device pattern':publicBrainProvider(session)==='guest-rawrphos'?'RAWRPHØS guest':'Local Ollama'}</span></>:<><p>Labeled preview · no Beast selected.</p><a href="/spark/index.html" className={styles.meet}>Meet a Beast <ArrowUpRight size={14} aria-hidden="true"/></a></>}
    </section>
    <section className={styles.notes}>
     <span>YOUR SPACE, YOUR CHOICE</span>
     <p>These controls change sound and motion. Camera, microphone and model connections require their own explicit action.</p>
     <p>Your local Beast history stays in this browser. Owner credentials stay in the owner Workshop.</p>
     <Link prefetch={false} href="/research">Read the research receipts <ArrowUpRight size={14} aria-hidden="true"/></Link>
    </section>
   </aside>
  </div>
 </main>;
}
