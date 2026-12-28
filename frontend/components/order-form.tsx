"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { ErrorNote } from "@/components/ui";
import { ApiError, request } from "@/lib/api";
import { formatDateTime, formatKRW, formatNumber } from "@/lib/format";
import { estimateOrder, exceedsCash, maxBuyQuantity, priceLimits, stepPrice, tickSize } from "@/lib/money";
import type { MarketStatus, Order, OrderType, Side } from "@/lib/types";

const sideName = { BUY: "매수", SELL: "매도" };
const typeName = { MARKET: "시장가", LIMIT: "지정가" };

function resultMessage(order: Order) {
  const name = sideName[order.side];
  if (order.status === "PENDING")
    return order.order_type === "LIMIT"
      ? `지정가 ${formatKRW(order.limit_price)} ${name} 주문을 접수했습니다. 조건을 만족하면 체결됩니다.`
      : `${name} 주문을 대기 접수했습니다. 다음 장 시가에 체결됩니다.`;
  if (order.status === "FILLED") return `${name} ${formatNumber(order.filled_quantity)}주를 체결했습니다.`;
  if (order.status === "CANCELED") return "이미 취소된 주문입니다.";
  if (order.status === "EXPIRED") return "만료된 주문입니다.";
  return `주문이 거부되었습니다. ${order.reject_reason ?? ""}`;
}

export function OrderForm({
  symbol,
  initialSide,
  price,
  change,
  market,
  available,
  sellable,
  disabled,
  onOrdered,
}: {
  symbol: string;
  initialSide: Side;
  price: string | undefined;
  change: string | undefined;
  market: MarketStatus | undefined;
  available: string | undefined;
  sellable: number | undefined;
  disabled: boolean;
  onOrdered: () => void;
}) {
  const [side, setSide] = useState<Side>(initialSide);
  const [orderType, setOrderType] = useState<OrderType>("MARKET");
  const [input, setInput] = useState("");
  const [limitInput, setLimitInput] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  // 결과를 알 수 없는 주문(네트워크 오류, 5xx)은 같은 client_order_id로 다시 보낸다.
  const attempt = useRef<{ key: string; id: string } | null>(null);

  const quantity = /^\d+$/.test(input) ? Number(input) : 0;
  const valid = Number.isSafeInteger(quantity) && quantity >= 1;
  const isLimit = orderType === "LIMIT";
  // 지정가 기본값은 현재가다. 한 번 정한 뒤에는 시세가 바뀌어도 유지한다.
  if (isLimit && limitInput === null && price) setLimitInput(String(stepPrice(Number(price) + 1, -1)));
  const limitPrice = Number(limitInput ?? "");
  const unitPrice = isLimit ? (limitPrice > 0 ? String(limitPrice) : undefined) : price;
  const limits = price && change ? priceLimits(price, change) : null;
  const priceError =
    !isLimit || !limitPrice
      ? null
      : limitPrice % tickSize(limitPrice) !== 0
        ? `호가 단위(${formatKRW(tickSize(limitPrice))})에 맞지 않습니다.`
        : limits && (limitPrice < limits.min || limitPrice > limits.max)
          ? "가격 제한폭을 벗어났습니다."
          : null;
  const estimate = unitPrice && valid ? estimateOrder(unitPrice, quantity) : null;
  const max =
    side === "SELL" ? sellable : unitPrice && available ? maxBuyQuantity(available, unitPrice) : undefined;
  const shortage = !valid
    ? null
    : side === "BUY"
      ? unitPrice && available && exceedsCash(available, unitPrice, quantity)
        ? "돈이 부족합니다"
        : null
      : sellable !== undefined && quantity > sellable
        ? "수량이 부족합니다"
        : null;
  const canSubmit = valid && !disabled && !shortage && (!isLimit || (limitPrice > 0 && !priceError));
  const closed = market?.is_open === false;

  function edit(change: () => void) {
    change();
    setConfirming(false);
    setError(null);
    setOrder(null);
  }

  function movePrice(direction: 1 | -1) {
    let next = stepPrice(limitPrice || Number(price ?? 0), direction);
    if (limits) next = Math.min(limits.max, Math.max(limits.min, next));
    edit(() => setLimitInput(String(next)));
  }

  async function submit() {
    const limit = isLimit ? String(limitPrice) : undefined;
    const key = `${side}:${orderType}:${limit}:${quantity}`;
    if (attempt.current?.key !== key) attempt.current = { key, id: crypto.randomUUID() };
    setBusy(true);
    setError(null);
    try {
      const result = await request<Order>("/orders", {
        method: "POST",
        body: {
          symbol,
          side,
          quantity,
          client_order_id: attempt.current.id,
          order_type: orderType,
          limit_price: limit,
        },
      });
      attempt.current = null;
      setOrder(result);
      setInput("");
      setConfirming(false);
      onOrdered();
    } catch (e) {
      const failure = e as ApiError;
      // 429는 처리 전에 막힌 것이라, 앞선 시도의 ID를 버리지 않는다.
      if (failure.status >= 400 && failure.status < 500 && failure.status !== 429) {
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

      <div className="flex gap-1">
        {(["MARKET", "LIMIT"] as const).map((t) => (
          <button key={t} type="button" className="tab" aria-pressed={orderType === t} disabled={busy} onClick={() => edit(() => setOrderType(t))}>
            {typeName[t]}
          </button>
        ))}
      </div>

      {closed && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
          장외 시간입니다.{" "}
          {isLimit
            ? "다음 거래일 시가가 조건을 만족하면 시가에 체결되고, 그날 폐장까지 유효합니다."
            : "주문은 대기로 접수되고 다음 장 시가에 체결됩니다."}
          {market?.next_open_at && ` (다음 개장 ${formatDateTime(market.next_open_at)})`}
        </p>
      )}

      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (canSubmit) setConfirming(true);
        }}
      >
        {isLimit && (
          <div className="text-sm">
            <label htmlFor="limit-price">지정가 (원)</label>
            <div className="mt-1 flex gap-2">
              <button
                type="button"
                className="btn-ghost"
                aria-label="가격 한 호가 내리기"
                disabled={busy || disabled || !(limitPrice || price) || (!!limits && limitPrice <= limits.min)}
                onClick={() => movePrice(-1)}
              >
                −
              </button>
              <input
                id="limit-price"
                className="input text-right"
                inputMode="numeric"
                value={limitInput ?? ""}
                disabled={busy || disabled}
                onChange={(e) => edit(() => setLimitInput(e.target.value.replace(/\D/g, "")))}
              />
              <button
                type="button"
                className="btn-ghost"
                aria-label="가격 한 호가 올리기"
                disabled={busy || disabled || !(limitPrice || price) || (!!limits && limitPrice >= limits.max)}
                onClick={() => movePrice(1)}
              >
                +
              </button>
            </div>
            {limits && (
              <p className="mt-1 text-slate-500">
                주문 가능 {formatKRW(limits.min)} ~ {formatKRW(limits.max)}
              </p>
            )}
            {priceError && <p className="mt-1 text-red-700">{priceError}</p>}
          </div>
        )}
        <div className="text-sm">
          <label htmlFor="quantity">수량</label>
          <div className="mt-1 flex gap-2">
            <button
              type="button"
              className="btn-ghost"
              aria-label="수량 1주 줄이기"
              disabled={busy || disabled || quantity <= 1}
              onClick={() => edit(() => setInput(String(quantity - 1)))}
            >
              −
            </button>
            <input
              id="quantity"
              className="input text-right"
              inputMode="numeric"
              value={input}
              disabled={busy || disabled}
              onChange={(e) => edit(() => setInput(e.target.value.replace(/\D/g, "")))}
            />
            <button
              type="button"
              className="btn-ghost"
              aria-label="수량 1주 늘리기"
              disabled={busy || disabled}
              onClick={() => edit(() => setInput(String(quantity + 1)))}
            >
              +
            </button>
          </div>
        </div>
        <p className="text-sm text-slate-500">
          {side === "BUY" ? "매수 가능(근사)" : "매도 가능"} {formatNumber(max)}주
          {side === "BUY" && ` · 가용 캐시 ${formatKRW(available)}`}
        </p>
        <dl className="grid grid-cols-2 gap-y-1 text-sm">
          <dt className="text-slate-500">{isLimit ? "가격 × 수량" : closed ? "예상 금액 (최근 가격 기준)" : "예상 금액"}</dt>
          <dd className="text-right">{formatKRW(estimate?.amount)}</dd>
          <dt className="text-slate-500">수수료 (0.05%)</dt>
          <dd className="text-right">{formatKRW(estimate?.fee)}</dd>
          <dt className="font-medium">{side === "BUY" ? "총액" : "정산 금액"}</dt>
          <dd className="text-right font-medium">
            {formatKRW(estimate && estimate.amount + (side === "BUY" ? estimate.fee : -estimate.fee))}
          </dd>
        </dl>
        {shortage && (
          <p role="alert" className="text-sm text-red-700">
            {shortage}
          </p>
        )}
        {!confirming && (
          <button className="btn w-full" disabled={!canSubmit}>
            {closed ? "대기 " : ""}
            {sideName[side]} 주문
          </button>
        )}
      </form>

      {confirming && (
        <div className="space-y-2 rounded-lg border border-slate-300 p-3">
          <p className="text-sm">
            {isLimit && `지정가 ${formatKRW(limitPrice)}에 `}
            {formatNumber(quantity)}주를 {closed ? "대기 " : ""}
            {sideName[side]}할까요?{" "}
            {isLimit
              ? "조건을 만족하지 않으면 대기로 접수됩니다."
              : "실제 체결 금액은 서버가 확인한 가격으로 정해집니다."}
          </p>
          <div className="flex gap-2">
            {/* 결과를 알 수 없는 주문은 잔액·시세가 바뀌어도 같은 client_order_id로 다시 보낼 수 있다. */}
            <button type="button" className="btn flex-1" disabled={busy || (!canSubmit && !unknownResult)} onClick={submit}>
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
