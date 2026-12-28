"use client";

import Link from "next/link";
import { useState } from "react";
import { Empty, ErrorNote, Loading, Pager, SideLabel, Signed } from "@/components/ui";
import { useApi } from "@/hooks/use-api";
import { formatDateTime, formatKRW, formatNumber } from "@/lib/format";
import type { Page, Trade } from "@/lib/types";

const LIMIT = 50;

export default function TradesPage() {
  const [offset, setOffset] = useState(0);
  const { data, error, loading } = useApi<Page<Trade>>(`/trades?limit=${LIMIT}&offset=${offset}`);

  return (
    <>
      <h1 className="text-xl font-bold">거래 내역</h1>
      <ErrorNote error={error} />
      <div className="card">
        {loading && <Loading />}
        {data && data.items.length === 0 && <Empty>체결된 거래가 없습니다.</Empty>}
        {data && data.items.length > 0 && (
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>체결 시각</th>
                  <th>종목</th>
                  <th>구분</th>
                  <th>수량</th>
                  <th>가격</th>
                  <th>거래 금액</th>
                  <th>수수료</th>
                  <th>실현 손익</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((t) => (
                  <tr key={t.id}>
                    <td data-label="체결 시각">{formatDateTime(t.created_at)}</td>
                    <td data-label="종목">
                      <Link className="underline" href={`/stocks/${t.symbol}`}>
                        {t.name}
                      </Link>
                    </td>
                    <td data-label="구분">
                      <SideLabel side={t.side} />
                    </td>
                    <td data-label="수량">{formatNumber(t.quantity)}</td>
                    <td data-label="가격">{formatKRW(t.price)}</td>
                    <td data-label="거래 금액">{formatKRW(t.total_amount)}</td>
                    <td data-label="수수료">{formatKRW(t.fee)}</td>
                    <td data-label="실현 손익">
                      <Signed value={t.realized_pnl} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && <Pager offset={offset} limit={LIMIT} total={data.total} onChange={setOffset} />}
      </div>
    </>
  );
}
