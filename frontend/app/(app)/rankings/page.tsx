"use client";

import { useState } from "react";
import { Empty, ErrorNote, Loading, Pager, Signed, Stat } from "@/components/ui";
import { useApi } from "@/hooks/use-api";
import { formatKRW, formatNumber } from "@/lib/format";
import type { Page, RankingEntry } from "@/lib/types";

const LIMIT = 50;
const byName = { total_value: "총자산", return_rate: "수익률" };
const periodName = { all: "전체", "7d": "7일", "30d": "30일" };

export default function RankingsPage() {
  const [filter, setFilter] = useState<{ by: keyof typeof byName; period: keyof typeof periodName; offset: number }>({
    by: "total_value",
    period: "all",
    offset: 0,
  });
  const { data, error, loading } = useApi<Page<RankingEntry> & { me: RankingEntry | null }>(
    `/rankings?by=${filter.by}&period=${filter.period}&limit=${LIMIT}&offset=${filter.offset}`,
  );
  const me = data?.me;

  return (
    <>
      <h1 className="text-xl font-bold">랭킹</h1>
      <div className="flex flex-wrap gap-x-6 gap-y-2">
        <div className="flex gap-1" role="group" aria-label="정렬 기준">
          {(["total_value", "return_rate"] as const).map((by) => (
            <button key={by} className="tab" aria-pressed={filter.by === by} onClick={() => setFilter((f) => ({ ...f, by, offset: 0 }))}>
              {byName[by]}
            </button>
          ))}
        </div>
        <div className="flex gap-1" role="group" aria-label="수익률 기간">
          {(["all", "7d", "30d"] as const).map((period) => (
            <button
              key={period}
              className="tab"
              aria-pressed={filter.period === period}
              onClick={() => setFilter((f) => ({ ...f, period, offset: 0 }))}
            >
              {periodName[period]}
            </button>
          ))}
        </div>
      </div>
      <ErrorNote error={error} />
      {me && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Stat label="내 순위">
            {formatNumber(me.rank)}위 / {formatNumber(data.total)}명
          </Stat>
          <Stat label="총자산">{formatKRW(me.total_value)}</Stat>
          <Stat label={`수익률 (${periodName[filter.period]})`}>
            <Signed value={me.return_rate} suffix="%" />
          </Stat>
        </div>
      )}
      <div className="card">
        {loading && <Loading />}
        {data && data.items.length === 0 && <Empty>랭킹 정보가 없습니다.</Empty>}
        {data && data.items.length > 0 && (
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>순위</th>
                  <th>닉네임</th>
                  <th>총자산</th>
                  <th>수익률 ({periodName[filter.period]})</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((e, i) => (
                  <tr key={filter.offset + i} className={e.is_me ? "bg-amber-50 font-semibold" : undefined}>
                    <td data-label="순위">{formatNumber(e.rank)}</td>
                    <td data-label="닉네임">
                      {e.nickname}
                      {e.is_me && " (나)"}
                    </td>
                    <td data-label="총자산">{formatKRW(e.total_value)}</td>
                    <td data-label={`수익률 (${periodName[filter.period]})`}>
                      <Signed value={e.return_rate} suffix="%" />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && <Pager offset={filter.offset} limit={LIMIT} total={data.total} onChange={(offset) => setFilter((f) => ({ ...f, offset }))} />}
      </div>
      <p className="text-sm text-slate-500">일별 스냅샷 기준이라 실시간 자산과 다를 수 있습니다.</p>
    </>
  );
}
