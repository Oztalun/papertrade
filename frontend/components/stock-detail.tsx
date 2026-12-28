"use client";

import { OrderForm } from "@/components/order-form";
import { WatchButton } from "@/components/watch-button";
import { ErrorNote, Loading, Signed } from "@/components/ui";
import { useApi } from "@/hooks/use-api";
import { formatDateTime, formatKRW, formatNumber, signColor } from "@/lib/format";
import type { Asset, MarketStatus, Portfolio, Quote, Side } from "@/lib/types";

const POLL_MS = 10_000;

export function StockDetail({ symbol, initialSide }: { symbol: string; initialSide: Side }) {
  const path = encodeURIComponent(symbol);
  const asset = useApi<Asset>(`/assets/${path}`);
  const quote = useApi<Quote>(`/quotes/${path}`, POLL_MS);
  const market = useApi<MarketStatus>("/market/status", POLL_MS);
  const portfolio = useApi<Portfolio>("/portfolio", POLL_MS);

  if (asset.error && !asset.data) return <ErrorNote error={asset.error} />;
  if (!asset.data) return <Loading />;

  const q = quote.data;
  const holding = portfolio.data?.holdings.find((h) => h.symbol === symbol);

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold">{asset.data.name}</h1>
          <p className="text-sm text-slate-500">
            {asset.data.symbol} · {asset.data.market}
            {market.data && ` · ${market.data.is_open ? "장중" : "장외"}`}
          </p>
        </div>
        <WatchButton symbol={symbol} />
      </div>
      <ErrorNote error={quote.error} />
      <div className="grid gap-4 md:grid-cols-[1fr_20rem] md:items-start">
        <div className="space-y-4">
          <section className="card">
            {quote.loading && <Loading />}
            {q && (
              <>
                <p className="text-3xl font-bold">{formatKRW(q.price)}</p>
                <p className={`mt-1 ${signColor(q.change)}`}>
                  전일 대비 <Signed value={q.change} /> (<Signed value={q.change_rate} suffix="%" />)
                </p>
                <dl className="mt-4 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
                  {[
                    ["시가", formatKRW(q.open)],
                    ["고가", formatKRW(q.high)],
                    ["저가", formatKRW(q.low)],
                    ["거래량", formatNumber(q.volume)],
                  ].map(([label, value]) => (
                    <div key={label}>
                      <dt className="text-slate-500">{label}</dt>
                      <dd>{value}</dd>
                    </div>
                  ))}
                </dl>
                <p className="mt-4 text-xs text-slate-500">
                  {formatDateTime(q.captured_at)} KST 기준 · 출처 {q.source} · {q.is_realtime ? "실시간" : "지연 시세"}
                  {quote.error && " · 갱신 실패, 마지막 값 표시 중"}
                </p>
              </>
            )}
          </section>
          <section className="card text-sm">
            <h2 className="mb-2 font-semibold">내 보유</h2>
            <ErrorNote error={portfolio.error} />
            {holding ? (
              <p>
                {formatNumber(holding.quantity)}주 (매도 예약 {formatNumber(holding.reserved_quantity)}주) · 평균 매입가{" "}
                {formatKRW(holding.average_price)} · 평가 손익 <Signed value={holding.unrealized_pnl} />
              </p>
            ) : (
              <p className="text-slate-500">{portfolio.data ? "보유하지 않은 종목입니다." : "—"}</p>
            )}
          </section>
        </div>
        <OrderForm
          key={symbol}
          symbol={symbol}
          initialSide={initialSide}
          price={q?.price}
          change={q?.change}
          market={market.data}
          available={portfolio.data?.available}
          sellable={portfolio.data ? (holding ? holding.quantity - holding.reserved_quantity : 0) : undefined}
          disabled={!asset.data.is_active}
          onOrdered={portfolio.reload}
        />
      </div>
    </>
  );
}
