import type { Metadata } from "next";
import { Suspense } from "react";
import { SiteHeader } from "@/components/site-header";
import { ChatView } from "@/components/chat/chat-view";

export const metadata: Metadata = { title: "Ask" };

export default function ChatPage() {
  return (
    <>
      <SiteHeader />
      <Suspense>
        <ChatView />
      </Suspense>
    </>
  );
}
