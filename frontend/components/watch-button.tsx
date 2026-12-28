"use client";

import { useState } from "react";
import { ErrorNote } from "@/components/ui";
import { useApi } from "@/hooks/use-api";
import { request } from "@/lib/api";
import type { Page, WatchItem } from "@/lib/types";

export function WatchButton({ symbol }: { symbol: string }) {
  // 상한이 50개라 한 번에 모두 받는다.
  const { data, error, reload } = useApi<Page<WatchItem>>("/watchlist?limit=50");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Error | null>(null);
  const watching = !!data?.items.some((w) => w.symbol === symbol);

  async function toggle() {
    setBusy(true);
    setFailure(null);
    try {
      await request(`/watchlist/${encodeURIComponent(symbol)}`, { method: watching ? "DELETE" : "PUT" });
      reload();
    } catch (e) {
      setFailure(e as Error);
    }
    setBusy(false);
  }

  return (
    <div className="space-y-2 text-right">
      <button className="btn-ghost" aria-pressed={watching} disabled={!data || busy} onClick={toggle}>
        {watching ? "★ 관심 해제" : "☆ 관심 등록"}
      </button>
      <ErrorNote error={failure ?? error} />
    </div>
  );
}
