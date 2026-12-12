import type { Metadata } from "next";
import { SiteHeader } from "@/components/site-header";
import { VoiceView } from "@/components/voice/voice-view";

export const metadata: Metadata = { title: "Voice" };

export default function VoicePage() {
  return (
    <>
      <SiteHeader />
      <VoiceView />
    </>
  );
}
