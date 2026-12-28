"use client";

import Link from "next/link";
import { useState } from "react";
import { Empty, ErrorNote, Loading, Pager } from "@/components/ui";
import { useApi } from "@/hooks/use-api";
import { NOTIFICATIONS_CHANGED_EVENT, request } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { NotificationPage, NotificationType } from "@/lib/types";

const LIMIT = 50;
const typeName: Record<NotificationType, string> = {
  ORDER_FILLED: "체결",
  ORDER_EXPIRED: "만료",
  ORDER_REJECTED: "거부",
  CASH_GRANT: "캐시 지급",
};

export default function NotificationsPage() {
  const [filter, setFilter] = useState({ unreadOnly: false, offset: 0 });
  const [busy, setBusy] = useState(false);
  const [readError, setReadError] = useState<Error | null>(null);
  const { data, error, loading, reload } = useApi<NotificationPage>(
    `/notifications?limit=${LIMIT}&offset=${filter.offset}${filter.unreadOnly ? "&unread_only=true" : ""}`,
    30_000,
  );

  async function markRead(path: string) {
    setBusy(true);
    setReadError(null);
    try {
      await request(path, { method: "POST" });
      window.dispatchEvent(new Event(NOTIFICATIONS_CHANGED_EVENT));
      reload();
    } catch (e) {
      setReadError(e as Error);
    }
    setBusy(false);
  }

  return (
    <>
      <h1 className="text-xl font-bold">알림</h1>
      <div className="flex flex-wrap items-center gap-1">
        {[false, true].map((unreadOnly) => (
          <button
            key={String(unreadOnly)}
            className="tab"
            aria-pressed={filter.unreadOnly === unreadOnly}
            onClick={() => setFilter({ unreadOnly, offset: 0 })}
          >
            {unreadOnly ? "읽지 않음" : "전체"}
          </button>
        ))}
        <button
          className="btn-ghost ml-auto"
          disabled={busy || !data?.unread_count}
          onClick={() => {
            setFilter((f) => ({ ...f, offset: 0 }));
            markRead("/notifications/read-all");
          }}
        >
          모두 읽음
        </button>
      </div>
      <ErrorNote error={error} />
      <ErrorNote error={readError} />
      <div className="card">
        {loading && <Loading />}
        {data && data.items.length === 0 && <Empty>알림이 없습니다.</Empty>}
        <ul className="divide-y divide-slate-100">
          {data?.items.map((n) => (
            <li key={n.id} className="flex items-start gap-3 py-3">
              <div className={`min-w-0 flex-1 ${n.is_read ? "text-slate-500" : "font-medium"}`}>
                <p className="break-words">{n.message}</p>
                <p className="mt-1 text-xs font-normal text-slate-500">
                  {!n.is_read && <span className="mr-1 text-red-600">새 알림 ·</span>}
                  {typeName[n.type]} · {formatDateTime(n.created_at)}
                  {n.order_id !== null && (
                    <>
                      {" · "}
                      <Link className="underline" href="/orders">
                        주문 내역
                      </Link>
                    </>
                  )}
                </p>
              </div>
              {!n.is_read && (
                <button className="btn-ghost shrink-0" disabled={busy} onClick={() => markRead(`/notifications/${n.id}/read`)}>
                  읽음
                </button>
              )}
            </li>
          ))}
        </ul>
        {data && <Pager offset={filter.offset} limit={LIMIT} total={data.total} onChange={(offset) => setFilter((f) => ({ ...f, offset }))} />}
      </div>
    </>
  );
}
