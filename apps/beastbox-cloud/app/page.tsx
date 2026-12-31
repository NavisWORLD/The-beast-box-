import Link from 'next/link';
import Details from '@/components/details-toggle';
import CageCreatureSwitch from '@/components/cage-creature-switch';
import TalkBeastLabel from '../components/talk-beast-label';
import HomepageCreature from '../components/homepage-creature';
import HomePocket from '../components/home-pocket';
import CosmicSupportWidget from '../components/cosmic-support-widget';
import { ArrowUpRight, BrainCircuit, Orbit, Sparkles } from 'lucide-react';
import BrandCrest from '@/components/brand-crest';
import KidJourneyRail from '@/components/kid-journey-rail';
import { ROOMS } from '@/lib/rooms';
import RoomLink from '@/components/room-link';

const ROOM_BLURBS:Record<string,string>={
 beast:'Hatch, name and care for your own beast.',
 cage:'Visit its habitat, talk to it and change its look.',
 game:'Take your Beast into the LOST COSMOS adventure.',
 brain:'Pick which brain your Beast thinks with.',
 lab:'See the real experiments and evidence.',
 settings:'Sound, motion and your saved Beast.'
};

const P=[
 {icon:Sparkles,title:'MEET YOUR BEAST',copy:'Create or load one companion, care for it, name it, and keep the same identity as you move through Beast Box.',href:'/spark/index.html'},
 {icon:Orbit,title:'EXPLORE + PLAY',copy:'Take your Beast into the Cage and LOST COSMOS. You can just play; the technical layers never have to get in the way.',href:'/beast-cage'},
 {icon:BrainCircuit,title:'GO DEEPER WHEN YOU WANT',copy:'Brain Bay and the Research Lab hold the models, experiments, sensors, evidence and advanced controls for people who want them.',href:'/brain-bay'}
];

export const metadata={title:'Beast Box · Meet your Beast'};
export default function Home(){
 return <main className="landing">
 <div className="starscape" aria-hidden="true"><span/><span/><span/><span/><span/><span/></div>
 <header className="public-header">
  <Link prefetch={false} className="brand" href="/" aria-label="Beast Box home"><BrandCrest className="brand-mark" size={42}/><span>BEAST BOX <small>BY CORY DAVIS</small></span></Link>
  <nav className="public-journey-links" aria-label="Beast Box journey">
   <a href="/spark/index.html"><span className="journey-icon" aria-hidden="true">🐣</span>My Beast</a>
   <Link href="/beast-cage" prefetch={false}><span className="journey-icon" aria-hidden="true">🏰</span>Beast Cage</Link>
   <Link href="/sol-game" prefetch={false}><span className="journey-icon" aria-hidden="true">🎮</span>Lost COSMOS</Link>
   <Link href="/beast-cage/field" prefetch={false}><span className="journey-icon" aria-hidden="true">📷</span>Lost COSMOS Field</Link>
   <Link href="/brain-bay" prefetch={false}><span className="journey-icon" aria-hidden="true">🧠</span>Brain Bay</Link>
   <Link href="/research" prefetch={false}><span className="journey-icon" aria-hidden="true">🔬</span>Research Lab</Link>
   <Link href="/workspace" prefetch={false}><span className="journey-icon" aria-hidden="true">🛠️</span>Workshop</Link>
  </nav>
  <span className="pill"><span className="pulse"/> DREAMERS · IDLERS · PLAYERS · BUILDERS</span>
  <Link prefetch={false} className="header-enter" href="/settings">Settings <ArrowUpRight size={16}/></Link>
 </header>

 <section className="hero">
  <div className="hero-copy">
   <div className="eyebrow"><Sparkles size={15}/> A universe for every curious mind</div>
   <h1>A place for every person.<br/><em>A universe for every idea.</em></h1>
   <p>Dreamer, idler with time to wander, player, builder, researcher, artist, or just curious: start with a little Beast and go only as deep as you want. The creature comes first. The machinery is there when you are ready for it.</p>
   <div className="hero-cta">
    <a href="/spark/index.html" className="primary-link">Meet My Beast <ArrowUpRight size={19}/></a>
    <Link prefetch={false} href="/beast-cage" className="secondary-link">Enter the Beast Cage <ArrowUpRight size={17}/></Link>
    <Link prefetch={false} href="/sol-game" className="secondary-link">Play LOST COSMOS <ArrowUpRight size={17}/></Link>
   </div>
   {/* Oct 30 cleanup (Cosmo's layout sheet D5/D7/D18): the one visible Talk control is the bottom launcher; the hero Talk link folds here, still one tap away. */}
   <details className="home-quick" data-home-quick><summary>Quick buttons</summary><div className="home-quick-groups">
    <div role="group" aria-label="Sound and talk"><span className="home-quick-group">Sound and talk</span><Link href="/beast-cage/talk" prefetch={false} className="secondary-link" data-talk-entry><TalkBeastLabel/> 💬</Link></div>
    <div role="group" aria-label="World"><span className="home-quick-group">World</span><Link href="/beast-cage/world" prefetch={false} className="secondary-link" data-home-open-world>Open the world <ArrowUpRight size={15}/></Link></div>
   </div></details>
   <div className="hero-foot"><span>✹ NO LOGIN TO MEET YOUR BEAST</span><span>◇ LOCAL-FIRST</span><span>◌ DEEP TOOLS WHEN YOU WANT THEM</span></div>
  </div>
  <div className="beast-landing-art" aria-label="Original cosmic habitat artwork with the galaxy companion"><div className="beast-landing-habitat"/><HomePocket/><div className="beast-landing-creature"><HomepageCreature/></div></div>
 </section>

 <div className="cage-details-row"><CageCreatureSwitch context="home"/>
 {/* Oct 30 cleanup (D11, D14, N2): the caption and the LIVE · CST chip fold into one honesty panel, one tap away (labels: Emeth's front_page_layout_labels). */}
 <details className="home-look-made" data-home-look-made><summary>How this look is made</summary>
  <p>Every label says where a thing comes from.</p>
  <ul><li>IBM seed RECORDED · growth SIMULATED</li><li>Clock: CST · SEEDED sun</li><li>Water, wind and motion · SIMULATED</li><li>Your own little universe · visual preview</li></ul>
 </details>
 <Details style={{textAlign:'center'}}><section className="value-strip"><span>MODEL ≠ MEMORY</span><span>MODEL ≠ STATE</span><span>MODEL ≠ AUTHORITY</span></section></Details></div>
 <section aria-label="Your Beast journey" style={{maxWidth:1100,margin:'0 auto',padding:'6px 20px 0',width:'100%'}}><KidJourneyRail/></section>
 <section className="feature-section">
  <div><p className="eyebrow">START SIMPLE · GO DEEP WHEN YOU WANT</p><h2>There is a door<br/><em>for however you think.</em></h2></div>
  <div className="feature-grid">{P.map(x=><RoomLink prefetch={false} key={x.title} href={x.href} className="feature-card" data-tone={P.indexOf(x)}><x.icon size={27}/><h3>{x.title}</h3><p>{x.copy}</p><span className="secondary-link">Open →</span></RoomLink>)}</div>
 </section>

 <section className="room-map" aria-labelledby="room-map-title">
  <p className="eyebrow">YOUR WORLD MAP</p>
  <h2 id="room-map-title">Where should your Beast go next?</h2>
  <div className="room-map-grid">{ROOMS.filter(room=>room.key!=='home').map(room=><RoomLink key={room.key} href={room.href} prefetch={false} className="room-tile" data-room={room.key}>
   <span className="room-tile-icon" aria-hidden="true">{room.icon}</span>
   <strong>{room.label}</strong>
   <small>{ROOM_BLURBS[room.key]}</small>
   <span className="room-tile-go" aria-hidden="true">Go →</span>
  </RoomLink>)}</div>
 </section>

 <CosmicSupportWidget/>

 <footer className="public-footer">
  <span>© CORY DAVIS · BEAST BOX</span>
  <span>MODEL ≠ SYSTEM · CONTINUITY ≠ CONSCIOUSNESS</span>
  <Link prefetch={false} href="/privacy">Privacy and info ↗</Link>
  <Link prefetch={false} href="/next">Gadget & watch ↗</Link>
  <Link prefetch={false} href="/try">Guest model ↗</Link>
  <Link prefetch={false} href="/messages">His messages ↗</Link>
  <Link prefetch={false} href="/research">Research ↗</Link>
  <a href="https://github.com/NavisWORLD/The-beast-box-" rel="noreferrer" target="_blank">Source ↗</a>
 </footer>
 </main>
}
