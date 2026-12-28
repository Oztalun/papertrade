"use client";

import { useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Empty, ErrorNote, Loading } from "@/components/ui";
import { useApi } from "@/hooks/use-api";
import { formatKRW } from "@/lib/format";
import { kstDateDaysAgo } from "@/lib/money";
import type { Snapshot } from "@/lib/types";

const RANGES = [
  { label: "1개월", days: 30 },
  { label: "3개월", days: 90 },
  { label: "1년", days: 365 },
  { label: "전체", days: null },
];
const SERIES = "#2a78d6";
const compact = new Intl.NumberFormat("ko-KR", { notation: "compact", maximumFractionDigits: 2 });

export function AssetChart() {
  const [days, setDays] = useState<number | null>(90);
  const [showTable, setShowTable] = useState(false);
  const { data, error, loading } = useApi<{ items: Snapshot[] }>(
    `/portfolio/history${days === null ? "" : `?from=${kstDateDaysAgo(days)}`}`,
  );
  const points = data?.items.map((s) => ({ ...s, total: Number(s.total_value) }));

  return (
    <section className="card">
      <div className="mb-3 flex flex-wrap items-center gap-1">
        <h2 className="mr-auto font-semibold">총자산 변화 (일별 종가 기준)</h2>
        {RANGES.map((r) => (
          <button key={r.label} className="tab" aria-pressed={days === r.days} onClick={() => setDays(r.days)}>
            {r.label}
          </button>
        ))}
        <button className="btn-ghost ml-2" aria-pressed={showTable} onClick={() => setShowTable((v) => !v)}>
          {showTable ? "그래프" : "표"}
        </button>
      </div>
      <ErrorNote error={error} />
      {loading && <Loading />}
      {points && points.length === 0 && <Empty>이 기간의 기록이 없습니다.</Empty>}
      {points && points.length > 0 && !showTable && (
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={points} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="snapshot_date" tick={{ fontSize: 12, fill: "#64748b" }} minTickGap={32} />
              <YAxis
                domain={["auto", "auto"]}
                tickFormatter={(v: number) => compact.format(v)}
                tick={{ fontSize: 12, fill: "#64748b" }}
                axisLine={false}
                tickLine={false}
                width={72}
              />
              <Tooltip
                content={({ active, payload }) => {
                  const s = payload?.[0]?.payload as Snapshot | undefined;
                  if (!active || !s) return null;
                  return (
                    <div className="rounded-lg border border-slate-200 bg-white p-2 text-xs shadow">
                      <p className="text-slate-500">{s.snapshot_date}</p>
                      <p className="font-semibold">총자산 {formatKRW(s.total_value)}</p>
                      <p>현금(USD 환산 포함) {formatKRW(s.cash_value)}</p>
                      <p>주식 {formatKRW(s.holdings_value)}</p>
                    </div>
                  );
                }}
              />
              <Line
                dataKey="total"
                stroke={SERIES}
                strokeWidth={2}
                dot={points.length === 1 ? { r: 4, fill: SERIES } : false}
                activeDot={{ r: 5 }}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
      {points && points.length > 0 && showTable && (
        <div className="max-h-64 overflow-auto">
          <table className="table">
            <thead>
              <tr>
                <th>날짜</th>
                <th>현금(USD 환산 포함)</th>
                <th>주식</th>
                <th>총자산</th>
              </tr>
            </thead>
            <tbody>
              {[...points].reverse().map((s) => (
                <tr key={s.snapshot_date}>
                  <td data-label="날짜">{s.snapshot_date}</td>
                  <td data-label="현금(USD 환산 포함)">{formatKRW(s.cash_value)}</td>
                  <td data-label="주식">{formatKRW(s.holdings_value)}</td>
                  <td data-label="총자산">{formatKRW(s.total_value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
