"use client";

import Link from "next/link";
import { useState } from "react";
import { Empty, ErrorNote, Loading, Pager, SideLabel } from "@/components/ui";
import { useApi } from "@/hooks/use-api";
import { request } from "@/lib/api";
import { formatDateTime, formatKRW, formatNumber } from "@/lib/format";
import type { Order, OrderStatus, Page } from "@/lib/types";

const LIMIT = 50;
const statusName: Record<OrderStatus, string> = {
  PENDING: "대기",
  FILLED: "체결",
  REJECTED: "거부",
  CANCELED: "취소",
  EXPIRED: "만료",
};

export default function OrdersPage() {
  const [filter, setFilter] = useState<{ status: OrderStatus | ""; offset: number }>({ status: "", offset: 0 });
  const [confirmId, setConfirmId] = useState<Order["id"] | null>(null);
  const [busy, setBusy] = useState(false);
  const [cancelError, setCancelError] = useState<Error | null>(null);
  const { data, error, loading, reload } = useApi<Page<Order>>(
    `/orders?limit=${LIMIT}&offset=${filter.offset}${filter.status && `&status=${filter.status}`}`,
  );

  async function cancel(id: Order["id"]) {
    setBusy(true);
    setCancelError(null);
    try {
      await request(`/orders/${id}/cancel`, { method: "POST" });
    } catch (e) {
      setCancelError(e as Error);
    }
    setConfirmId(null);
    setBusy(false);
    reload();
  }

  return (
    <>
      <h1 className="text-xl font-bold">주문 내역</h1>
      <div className="flex gap-1">
        {(["", "PENDING", "FILLED", "REJECTED", "CANCELED", "EXPIRED"] as const).map((status) => (
          <button key={status} className="tab" aria-pressed={filter.status === status} onClick={() => setFilter({ status, offset: 0 })}>
            {status ? statusName[status] : "전체"}
          </button>
        ))}
      </div>
      <ErrorNote error={error} />
      <ErrorNote error={cancelError} />
      <div className="card">
        {loading && <Loading />}
        {data && data.items.length === 0 && <Empty>주문이 없습니다.</Empty>}
        {data && data.items.length > 0 && (
          <div className="overflow-x-auto">
            <table className="table">
              <thead>
                <tr>
                  <th>접수 시각</th>
                  <th>종목</th>
                  <th>구분</th>
                  <th>유형</th>
                  <th>지정가</th>
                  <th>체결/주문</th>
                  <th>접수 가격</th>
                  <th>예약 금액</th>
                  <th>상태</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {data.items.map((o) => (
                  <tr key={o.id}>
                    <td data-label="접수 시각">{formatDateTime(o.created_at)}</td>
                    <td data-label="종목">
                      <Link className="underline" href={`/stocks/${o.symbol}`}>
                        {o.name}
                      </Link>
                    </td>
                    <td data-label="구분">
                      <SideLabel side={o.side} />
                    </td>
                    <td data-label="유형">{o.order_type === "LIMIT" ? "지정가" : "시장가"}</td>
                    <td data-label="지정가">{formatKRW(o.limit_price)}</td>
                    <td data-label="체결/주문">
                      {formatNumber(o.filled_quantity)} / {formatNumber(o.quantity)}
                    </td>
                    <td data-label="접수 가격">{formatKRW(o.reference_price)}</td>
                    <td data-label="예약 금액">{o.status === "PENDING" && o.side === "BUY" ? formatKRW(o.reserved_amount) : "—"}</td>
                    <td data-label="상태">
                      {statusName[o.status]}
                      {o.reject_reason && <span className="ml-1 text-xs text-slate-500">({o.reject_reason})</span>}
                    </td>
                    <td>
                      {o.status === "PENDING" &&
                        (confirmId === o.id ? (
                          <span className="flex gap-1">
                            <button className="btn" disabled={busy} onClick={() => cancel(o.id)}>
                              취소 확정
                            </button>
                            <button className="btn-ghost" disabled={busy} onClick={() => setConfirmId(null)}>
                              유지
                            </button>
                          </span>
                        ) : (
                          <button className="btn-ghost" disabled={busy} onClick={() => setConfirmId(o.id)}>
                            주문 취소
                          </button>
                        ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {data && <Pager offset={filter.offset} limit={LIMIT} total={data.total} onChange={(offset) => setFilter((f) => ({ ...f, offset }))} />}
      </div>
    </>
  );
}
