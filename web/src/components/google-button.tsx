"use client";

import Script from "next/script";
import { useCallback, useEffect, useRef } from "react";

const CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID;

type Gis = {
  accounts: {
    id: {
      initialize: (o: { client_id: string; callback: (r: { credential: string }) => void }) => void;
      renderButton: (el: HTMLElement, o: Record<string, unknown>) => void;
    };
  };
};

/** "Sign in with Google" via Google Identity Services. The ID token is verified by the backend. */
export function GoogleButton({ onCredential }: { onCredential: (credential: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const cb = useRef(onCredential);
  useEffect(() => { cb.current = onCredential; }, [onCredential]);

  const render = useCallback(() => {
    const google = (window as unknown as { google?: Gis }).google;
    if (!CLIENT_ID || !google || !box.current) return;
    google.accounts.id.initialize({ client_id: CLIENT_ID, callback: (r) => cb.current(r.credential) });
    google.accounts.id.renderButton(box.current, {
      theme: "filled_black", size: "large", shape: "pill", text: "continue_with", width: box.current.offsetWidth || 320,
    });
  }, []);

  // Script already loaded (client-side navigation back to this page): render straight away.
  useEffect(() => { render(); }, [render]);

  if (!CLIENT_ID) return null;
  return (
    <>
      <Script src="https://accounts.google.com/gsi/client" strategy="afterInteractive" onLoad={render} />
      <div className="my-5 flex items-center gap-3 text-xs text-muted">
        <span className="h-px flex-1 bg-line" /> or <span className="h-px flex-1 bg-line" />
      </div>
      <div ref={box} className="flex min-h-[44px] w-full justify-center" />
    </>
  );
}
