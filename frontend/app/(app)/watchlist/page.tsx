"use client";

import Link from "next/link";
import { useState } from "react";
import { Empty, ErrorNote, Loading } from "@/components/ui";
import { useApi } from "@/hooks/use-api";
import { request } from "@/lib/api";
import type { Page, WatchItem } from "@/lib/types";

export default function WatchlistPage() {
  // 상한이 50개라 페이지를 나누지 않는다.
  const { data, error, loading, reload } = useApi<Page<WatchItem>>("/watchlist?limit=50");
  const [busy, setBusy] = useState(false);
  const [removeError, setRemoveError] = useState<Error | null>(null);

  async function remove(symbol: string) {
    setBusy(true);
    setRemoveError(null);
    try {
      await request(`/watchlist/${encodeURIComponent(symbol)}`, { method: "DELETE" });
      reload();
    } catch (e) {
      setRemoveError(e as Error);
    }
    setBusy(false);
  }

  return (
    <>
      <h1 className="text-xl font-bold">관심 종목</h1>
      {data && <p className="text-sm text-slate-500">{data.total} / 50개</p>}
      <ErrorNote error={error} />
      <ErrorNote error={removeError} />
      <div className="card">
        {loading && <Loading />}
        {data && data.items.length === 0 && (
          <Empty>
            관심 종목이 없습니다. <Link className="underline" href="/stocks">종목 검색</Link>
          </Empty>
        )}
        <ul className="divide-y divide-slate-100">
          {data?.items.map((w) => (
            <li key={w.symbol} className="flex items-center gap-3 py-2">
              <Link href={`/stocks/${w.symbol}`} className="min-w-0 flex-1 py-1 hover:bg-slate-50">
                <span className="mr-3 font-medium">{w.name}</span>
                <span className="text-sm text-slate-500">
                  {w.symbol} · {w.market}
                </span>
              </Link>
              <button className="btn-ghost shrink-0" aria-label={`${w.name} 관심 해제`} disabled={busy} onClick={() => remove(w.symbol)}>
                해제
              </button>
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}
