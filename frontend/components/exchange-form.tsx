"use client";

import { useRef, useState } from "react";
import { ErrorNote } from "@/components/ui";
import { ApiError, request } from "@/lib/api";
import { formatKRW, formatUSD } from "@/lib/format";
import { estimateExchange } from "@/lib/money";
import type { Currency, FxExchange, FxWallet } from "@/lib/types";

const money = (currency: Currency, value: string | number | undefined) =>
  currency === "KRW" ? formatKRW(value) : formatUSD(value);

// 조사는 통화 단위의 받침을 따른다: "원을/원으로", "USD를/USD로"
const asObject = (currency: Currency, value: string) => `${money(currency, value)}${currency === "KRW" ? "을" : "를"}`;
const asTarget = (currency: Currency, value: string) => `${money(currency, value)}${currency === "KRW" ? "으로" : "로"}`;

export function ExchangeForm({
  rate,
  wallet,
  onExchanged,
}: {
  rate: string | undefined;
  wallet: FxWallet | undefined;
  onExchanged: () => void;
}) {
  const [from, setFrom] = useState<Currency>("KRW");
  const [input, setInput] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [result, setResult] = useState<FxExchange | null>(null);
  // 결과를 알 수 없는 환전(네트워크 오류, 5xx)은 같은 client_exchange_id로 다시 보낸다.
  const attempt = useRef<{ key: string; id: string } | null>(null);

  const to: Currency = from === "KRW" ? "USD" : "KRW";
  const amount = input.replace(/\.$/, "");
  const value = Number(amount);
  const available = from === "KRW" ? wallet?.krw_available : wallet?.usd_balance;
  const estimate = rate && value > 0 ? estimateExchange(from, amount, rate) : null;
  const problem = !estimate
    ? null
    : available !== undefined && value > Number(available)
      ? "돈이 부족합니다"
      : estimate.received === 0
        ? "환전 금액이 너무 작습니다"
        : null;
  const canSubmit = !!estimate && !!wallet && !problem;
  const unknownResult = error && (error.status === 0 || error.status >= 500);

  function edit(change: () => void) {
    change();
    setConfirming(false);
    setError(null);
    setResult(null);
  }

  async function submit() {
    const key = `${from}:${amount}`;
    if (attempt.current?.key !== key) attempt.current = { key, id: crypto.randomUUID() };
    setBusy(true);
    setError(null);
    try {
      const response = await request<FxExchange>("/fx/exchange", {
        method: "POST",
        body: { from_currency: from, to_currency: to, amount, client_exchange_id: attempt.current.id },
      });
      attempt.current = null;
      setResult(response);
      setInput("");
      setConfirming(false);
      onExchanged();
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

  return (
    <section className="card space-y-3">
      <div className="flex gap-1">
        {(["KRW", "USD"] as const).map((c) => (
          <button
            key={c}
            type="button"
            className="tab"
            aria-pressed={from === c}
            disabled={busy}
            onClick={() =>
              edit(() => {
                setFrom(c);
                setInput("");
              })
            }
          >
            {c === "KRW" ? "원화 → 달러" : "달러 → 원화"}
          </button>
        ))}
      </div>
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (canSubmit) setConfirming(true);
        }}
      >
        <label className="block text-sm">
          보내는 금액 ({from})
          <input
            className="input mt-1 text-right"
            inputMode={from === "KRW" ? "numeric" : "decimal"}
            value={input}
            disabled={busy}
            onChange={(e) => {
              const next = e.target.value.replace(/,/g, "");
              if ((from === "KRW" ? /^\d*$/ : /^\d*(\.\d{0,2})?$/).test(next)) edit(() => setInput(next));
            }}
          />
        </label>
        <p className="text-sm text-slate-500">환전 가능 {money(from, available)}</p>
        <dl className="grid grid-cols-2 gap-y-1 text-sm">
          <dt className="text-slate-500">수수료 (0.1%)</dt>
          <dd className="text-right">{money(from, estimate?.fee)}</dd>
          <dt className="font-medium">예상 받는 금액</dt>
          <dd className="text-right font-medium">{money(to, estimate?.received)}</dd>
        </dl>
        {problem && (
          <p role="alert" className="text-sm text-red-700">
            {problem}
          </p>
        )}
        {!confirming && (
          <button className="btn w-full" disabled={!canSubmit}>
            환전
          </button>
        )}
      </form>

      {confirming && (
        <div className="space-y-2 rounded-lg border border-slate-300 p-3">
          <p className="text-sm">{asObject(from, amount)} 환전할까요? 실제 환율은 서버가 확인한 값으로 정해집니다.</p>
          <div className="flex gap-2">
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
        <p className="text-sm text-slate-600">처리 여부가 확실하지 않으면 환전 내역을 먼저 확인하세요.</p>
      )}
      {result && (
        <p role="status" className="rounded-lg bg-slate-100 px-3 py-2 text-sm">
          {asObject(result.from_currency, result.from_amount)} {asTarget(result.to_currency, result.to_amount)} 환전했습니다.
        </p>
      )}
    </section>
  );
}
