"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { ErrorNote } from "@/components/ui";
import { ApiError, request } from "@/lib/api";
import { formatDateTime, formatKRW, formatNumber } from "@/lib/format";
import { estimateOrder, maxBuyQuantity } from "@/lib/money";
import type { MarketStatus, Order, Side } from "@/lib/types";

const sideName = { BUY: "매수", SELL: "매도" };

function resultMessage(order: Order) {
  const name = sideName[order.side];
  if (order.status === "PENDING") return `${name} 주문을 대기 접수했습니다. 다음 장 시가에 체결됩니다.`;
  if (order.status === "FILLED") return `${name} ${formatNumber(order.filled_quantity)}주를 체결했습니다.`;
  if (order.status === "CANCELED") return "이미 취소된 주문입니다.";
  return `주문이 거부되었습니다. ${order.reject_reason ?? ""}`;
}

export function OrderForm({
  symbol,
  initialSide,
  price,
  market,
  available,
  sellable,
  disabled,
  onOrdered,
}: {
  symbol: string;
  initialSide: Side;
  price: string | undefined;
  market: MarketStatus | undefined;
  available: string | undefined;
  sellable: number | undefined;
  disabled: boolean;
  onOrdered: () => void;
}) {
  const [side, setSide] = useState<Side>(initialSide);
  const [input, setInput] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  // 결과를 알 수 없는 주문(네트워크 오류, 5xx)은 같은 client_order_id로 다시 보낸다.
  const attempt = useRef<{ key: string; id: string } | null>(null);

  const quantity = /^\d+$/.test(input) ? Number(input) : 0;
  const valid = Number.isSafeInteger(quantity) && quantity >= 1;
  const estimate = price && valid ? estimateOrder(price, quantity) : null;
  const max = side === "SELL" ? sellable : price && available ? maxBuyQuantity(available, price) : undefined;
  const closed = market?.is_open === false;

  function edit(change: () => void) {
    change();
    setConfirming(false);
    setError(null);
    setOrder(null);
  }

  async function submit() {
    const key = `${side}:${quantity}`;
    if (attempt.current?.key !== key) attempt.current = { key, id: crypto.randomUUID() };
    setBusy(true);
    setError(null);
    try {
      const result = await request<Order>("/orders", {
        method: "POST",
        body: { symbol, side, quantity, client_order_id: attempt.current.id },
      });
      attempt.current = null;
      setOrder(result);
      setInput("");
      setConfirming(false);
      onOrdered();
    } catch (e) {
      const failure = e as ApiError;
      if (failure.status >= 400 && failure.status < 500) {
        attempt.current = null;
        setConfirming(false);
      }
      setError(failure);
    } finally {
      setBusy(false);
    }
  }

  const unknownResult = error && (error.status === 0 || error.status >= 500);

  return (
    <section className="card space-y-3">
      <div className="flex gap-1">
        {(["BUY", "SELL"] as const).map((s) => (
          <button key={s} type="button" className="tab" aria-pressed={side === s} disabled={busy} onClick={() => edit(() => setSide(s))}>
            {sideName[s]}
          </button>
        ))}
      </div>

      {closed && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
          장외 시간입니다. 주문은 대기로 접수되고 다음 장 시가에 체결됩니다.
          {market?.next_open_at && ` (다음 개장 ${formatDateTime(market.next_open_at)})`}
        </p>
      )}

      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (valid) setConfirming(true);
        }}
      >
        <label className="block text-sm">
          수량
          <input
            className="input mt-1"
            inputMode="numeric"
            value={input}
            disabled={busy || disabled}
            onChange={(e) => edit(() => setInput(e.target.value.replace(/\D/g, "")))}
          />
        </label>
        <p className="text-sm text-slate-500">
          {side === "BUY" ? "매수 가능(근사)" : "매도 가능"} {formatNumber(max)}주
          {side === "BUY" && ` · 가용 캐시 ${formatKRW(available)}`}
        </p>
        <dl className="grid grid-cols-2 gap-y-1 text-sm">
          <dt className="text-slate-500">{closed ? "예상 금액 (최근 가격 기준)" : "예상 금액"}</dt>
          <dd className="text-right">{formatKRW(estimate?.amount)}</dd>
          <dt className="text-slate-500">수수료 (0.05%)</dt>
          <dd className="text-right">{formatKRW(estimate?.fee)}</dd>
          <dt className="font-medium">{side === "BUY" ? "필요 금액" : "정산 금액"}</dt>
          <dd className="text-right font-medium">
            {formatKRW(estimate && estimate.amount + (side === "BUY" ? estimate.fee : -estimate.fee))}
          </dd>
        </dl>
        {valid && max !== undefined && quantity > max && (
          <p className="text-sm text-amber-700">주문 가능 수량을 넘었습니다.</p>
        )}
        {!confirming && (
          <button className="btn w-full" disabled={!valid || disabled}>
            {closed ? "대기 " : ""}
            {sideName[side]} 주문
          </button>
        )}
      </form>

      {confirming && (
        <div className="space-y-2 rounded-lg border border-slate-300 p-3">
          <p className="text-sm">
            {formatNumber(quantity)}주를 {closed ? "대기 " : ""}
            {sideName[side]}할까요? 실제 체결 금액은 서버가 확인한 가격으로 정해집니다.
          </p>
          <div className="flex gap-2">
            <button type="button" className="btn flex-1" disabled={busy} onClick={submit}>
              {busy ? "처리 중…" : "확인"}
            </button>
            <button type="button" className="btn-ghost" disabled={busy} onClick={() => setConfirming(false)}>
              닫기
            </button>
          </div>
        </div>
      )}

      <ErrorNote error={error} />
      {unknownResult && (
        <p className="text-sm text-slate-600">
          접수 여부가 확실하지 않으면 <Link className="underline" href="/orders">주문 내역</Link>을 먼저 확인하세요.
        </p>
      )}
      {order && (
        <p
          role={order.status === "REJECTED" ? "alert" : "status"}
          className={`rounded-lg px-3 py-2 text-sm ${order.status === "REJECTED" ? "bg-red-50 text-red-700" : "bg-slate-100"}`}
        >
          {resultMessage(order)}{" "}
          <Link className="underline" href="/orders">
            주문 내역
          </Link>
        </p>
      )}
    </section>
  );
}
