"use client";

import { useState } from "react";
import { ExchangeForm } from "@/components/exchange-form";
import { Empty, ErrorNote, Loading, Pager, Signed, Stat } from "@/components/ui";
import { useApi } from "@/hooks/use-api";
import { formatDateTime, formatKRW, formatUSD } from "@/lib/format";
import type { FxExchange, FxRate, FxWallet, Page } from "@/lib/types";

const LIMIT = 50;
const money = (currency: string, value: string) => (currency === "KRW" ? formatKRW(value) : formatUSD(value));

export default function FxPage() {
  const [offset, setOffset] = useState(0);
  const rate = useApi<FxRate>("/fx/rate", 30_000);
  const wallet = useApi<FxWallet>("/fx/wallet", 30_000);
  const history = useApi<Page<FxExchange>>(`/fx/exchanges?limit=${LIMIT}&offset=${offset}`);
  const w = wallet.data;

  function reload() {
    wallet.reload();
    history.reload();
    setOffset(0);
  }

  return (
    <>
      <h1 className="text-xl font-bold">환전</h1>
      <ErrorNote error={rate.error} />
      <ErrorNote error={wallet.error} />
      <div className="grid gap-4 md:grid-cols-[1fr_20rem] md:items-start">
        <div className="space-y-4">
          <section className="card">
            {rate.loading && <Loading />}
            {rate.data && (
              <>
                <p className="text-2xl font-bold">1 USD = {formatKRW(rate.data.rate)}</p>
                <p className="mt-1 text-xs text-slate-500">
                  {formatDateTime(rate.data.captured_at)} KST 기준 · 출처 {rate.data.source}
                  {rate.error && " · 갱신 실패, 마지막 값 표시 중"}
                </p>
              </>
            )}
          </section>
          {w && (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Stat label="원화 주문 가능">{formatKRW(w.krw_available)}</Stat>
              <Stat label="USD 잔액">{formatUSD(w.usd_balance)}</Stat>
              <Stat label="USD 원화 환산">{formatKRW(w.usd_value_krw)}</Stat>
              <Stat label="USD 취득 원가">{formatKRW(w.usd_cost_krw)}</Stat>
              <Stat label="환평가 손익">
                <Signed value={w.unrealized_pnl} />
              </Stat>
              <Stat label="환실현 손익">
                <Signed value={w.realized_pnl} />
              </Stat>
            </div>
          )}
        </div>
        <ExchangeForm rate={rate.error ? undefined : rate.data?.rate} wallet={w} onExchanged={reload} />
      </div>
      <section className="card">
        <h2 className="mb-2 font-semibold">환전 내역</h2>
        <ErrorNote error={history.error} />
        {history.loading && <Loading />}
        {history.data && history.data.items.length === 0 && <Empty>환전 내역이 없습니다.</Empty>}
        {history.data && history.data.items.length > 0 && (
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>시각</th>
                  <th>보낸 금액</th>
                  <th>받은 금액</th>
                  <th>환율</th>
                  <th>수수료</th>
                  <th>환실현 손익</th>
                </tr>
              </thead>
              <tbody>
                {history.data.items.map((x) => (
                  <tr key={x.id}>
                    <td data-label="시각">{formatDateTime(x.created_at)}</td>
                    <td data-label="보낸 금액">{money(x.from_currency, x.from_amount)}</td>
                    <td data-label="받은 금액">{money(x.to_currency, x.to_amount)}</td>
                    <td data-label="환율">{formatKRW(x.rate)}</td>
                    <td data-label="수수료">{money(x.from_currency, x.fee)}</td>
                    <td data-label="환실현 손익">
                      <Signed value={x.realized_pnl} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {history.data && <Pager offset={offset} limit={LIMIT} total={history.data.total} onChange={setOffset} />}
      </section>
    </>
  );
}
