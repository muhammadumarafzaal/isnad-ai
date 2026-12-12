import type { Metadata } from "next";
import { Suspense } from "react";
import { SiteHeader } from "@/components/site-header";
import { ExploreView } from "@/components/explore/explore-view";

export const metadata: Metadata = { title: "Explore" };

export default function ExplorePage() {
  return (
    <>
      <SiteHeader />
      <Suspense>
        <ExploreView />
      </Suspense>
    </>
  );
}
