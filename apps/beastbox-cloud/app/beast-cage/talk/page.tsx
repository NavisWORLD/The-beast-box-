import type { Metadata } from 'next';
import JourneyLinks from '@/components/journey-links';
import BeastCageTalk from '@/components/beast-cage-talk';
import Link from 'next/link';
import UniverseRoomShell from '@/components/universe-room-shell';
export const metadata: Metadata = { title: 'Talk to your beast · Beast Box', description: 'A real guest chat with RAWRPHØS and an animated cosmic companion. Guest sessions do not access owner memory.' };
export default function TalkPage() {
  return <UniverseRoomShell current="/beast-cage/talk" label="Talk to your Beast">
    <div className="room-strip"><JourneyLinks current="talk" label="Beast Box rooms"/><Link href="/workspace?owner=1" style={{fontSize:12,color:"#ddd1ff"}}>Workshop (owner unlock) ↗</Link></div>
    <BeastCageTalk />
  </UniverseRoomShell>;
}
