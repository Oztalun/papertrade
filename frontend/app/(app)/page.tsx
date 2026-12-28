"use client";

import Link from "next/link";
import { AssetChart } from "@/components/asset-chart";
import { Empty, ErrorNote, Loading, Signed, Stat } from "@/components/ui";
import { useApi } from "@/hooks/use-api";
import { formatDateTime, formatKRW, formatNumber, formatUSD } from "@/lib/format";
import type { Account, Portfolio } from "@/lib/types";

export default function DashboardPage() {
  const portfolio = useApi<Portfolio>("/portfolio", 30_000);
  const account = useApi<Account>("/account");
  const p = portfolio.data;

  return (
    <>
      <h1 className="text-xl font-bold">대시보드</h1>
      <ErrorNote error={portfolio.error} />
      <ErrorNote error={account.error} />
      {portfolio.loading && <Loading />}
      {p && (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Stat label="총자산">{formatKRW(p.total_value)}</Stat>
            <Stat label="총수익률">
              <Signed value={p.return_rate} suffix="%" />
            </Stat>
            <Stat label="평가 손익">
              <Signed value={p.unrealized_pnl} />
            </Stat>
            <Stat label="실현 손익">
              <Signed value={p.realized_pnl} />
            </Stat>
            <Stat label="보유 현금">{formatKRW(p.balance)}</Stat>
            <Stat label="주문 가능 캐시">{formatKRW(p.available)}</Stat>
            <Stat label="대기 주문 예약">{formatKRW(p.reserved_amount)}</Stat>
            <Stat label="주식 평가 금액">{formatKRW(p.holdings_value)}</Stat>
            <Stat label="USD 잔액">{formatUSD(p.usd_balance)}</Stat>
            <Stat label="USD 원화 환산">{formatKRW(p.usd_value_krw)}</Stat>
            <Stat label="환평가 손익">
              <Signed value={p.fx_unrealized_pnl} />
            </Stat>
            <Stat label="환실현 손익">
              <Signed value={p.fx_realized_pnl} />
            </Stat>
          </div>
          <p className="text-sm text-slate-500">
            투자 원금 {formatKRW(p.principal)}
            {p.fx_rate !== null && ` · 적용 환율 1 USD = ${formatKRW(p.fx_rate)}`}
            {account.data && ` · 계좌 개설 ${formatDateTime(account.data.created_at)}`}
          </p>
        </>
      )}
      <AssetChart />
      {p && (
        <section className="card">
          <h2 className="mb-2 font-semibold">보유 종목</h2>
          {p.holdings.length === 0 ? (
            <Empty>
              보유 종목이 없습니다. <Link className="underline" href="/stocks">종목 검색</Link>
            </Empty>
          ) : (
            <div className="overflow-x-auto">
              <table className="table">
                <thead>
                  <tr>
                    <th>종목</th>
                    <th>보유 (예약)</th>
                    <th>평균 매입가</th>
                    <th>현재가</th>
                    <th>평가 금액</th>
                    <th>평가 손익</th>
                    <th>수익률</th>
                    <th>시세 시각</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {p.holdings.map((h) => (
                    <tr key={h.symbol}>
                      <td data-label="종목">
                        <Link className="underline" href={`/stocks/${h.symbol}`}>
                          {h.name}
                        </Link>
                      </td>
                      <td data-label="보유 (예약)">
                        {formatNumber(h.quantity)} ({formatNumber(h.reserved_quantity)})
                      </td>
                      <td data-label="평균 매입가">{formatKRW(h.average_price)}</td>
                      <td data-label="현재가">{formatKRW(h.current_price)}</td>
                      <td data-label="평가 금액">{formatKRW(h.value)}</td>
                      <td data-label="평가 손익">
                        <Signed value={h.unrealized_pnl} />
                      </td>
                      <td data-label="수익률">
                        <Signed value={h.return_rate} suffix="%" />
                      </td>
                      <td data-label="시세 시각">{formatDateTime(h.quote_captured_at)}</td>
                      <td>
                        <Link className="btn-ghost" href={`/stocks/${h.symbol}?side=SELL`}>
                          매도
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </>
  );
}
