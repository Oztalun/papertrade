"use client";

import { useState } from "react";
import { Empty, ErrorNote, Loading, Pager } from "@/components/ui";
import { useApi } from "@/hooks/use-api";
import { request } from "@/lib/api";
import { formatDateTime, formatKRW } from "@/lib/format";
import type { AdminUser, Page, User } from "@/lib/types";

const LIMIT = 50;
const MAX_GRANT = 1_000_000_000;

export default function AdminPage() {
  const me = useApi<User>("/auth/me");
  if (me.data && !me.data.is_admin) return <ErrorNote error={{ message: "관리자만 볼 수 있는 화면입니다." }} />;
  if (me.data) return <AdminUsers myId={me.data.id} />;
  return me.error ? <ErrorNote error={me.error} /> : <Loading />;
}

function AdminUsers({ myId }: { myId: number }) {
  const [input, setInput] = useState("");
  const [search, setSearch] = useState({ query: "", offset: 0 });
  const [amounts, setAmounts] = useState<Record<number, string>>({});
  // 지급과 상태 변경은 한 번 더 확인한 뒤 보낸다.
  const [pending, setPending] = useState<{ label: string; path: string; body: object } | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<Error | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const { data, error, loading, reload } = useApi<Page<AdminUser>>(
    `/admin/users?query=${encodeURIComponent(search.query)}&limit=${LIMIT}&offset=${search.offset}`,
  );

  function ask(label: string, path: string, body: object) {
    setActionError(null);
    setDone(null);
    setPending({ label, path, body });
  }

  async function confirm() {
    if (!pending) return;
    setBusy(true);
    try {
      await request(pending.path, { method: "POST", body: pending.body });
      setDone(`${pending.label} 완료`);
      setAmounts({});
    } catch (e) {
      setActionError(e as Error);
    }
    setPending(null);
    setBusy(false);
    reload();
  }

  return (
    <>
      <h1 className="text-xl font-bold">관리자 · 사용자 관리</h1>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setSearch({ query: input.trim(), offset: 0 });
        }}
      >
        <input
          className="input min-w-0"
          type="search"
          aria-label="이메일 또는 닉네임"
          placeholder="이메일 또는 닉네임"
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />
        <button className="btn shrink-0">검색</button>
      </form>
      <ErrorNote error={error} />
      {pending && (
        <div className="card space-y-2" role="alertdialog" aria-label="작업 확인">
          <p className="text-sm break-words">{pending.label}할까요?</p>
          <div className="flex gap-2">
            <button className="btn" disabled={busy} onClick={confirm}>
              {busy ? "처리 중…" : "확인"}
            </button>
            <button className="btn-ghost" disabled={busy} onClick={() => setPending(null)}>
              닫기
            </button>
          </div>
        </div>
      )}
      <ErrorNote error={actionError} />
      {done && (
        <p role="status" className="rounded-lg bg-slate-100 px-3 py-2 text-sm break-words">
          {done}
        </p>
      )}
      <div className="card">
        {loading && <Loading />}
        {data && data.items.length === 0 && <Empty>사용자가 없습니다.</Empty>}
        <ul className="divide-y divide-slate-100">
          {data?.items.map((u) => {
            const amount = amounts[u.id] ?? "";
            const valid = Number(amount) >= 1 && Number(amount) <= MAX_GRANT;
            return (
              <li key={u.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-3">
                <div className="min-w-0 flex-1 basis-60">
                  <p className="font-medium break-words">
                    {u.nickname}
                    {u.is_admin && <span className="ml-2 text-xs text-slate-500">관리자</span>}
                    {!u.is_active && <span className="ml-2 text-xs text-red-600">비활성</span>}
                  </p>
                  <p className="text-sm break-all text-slate-500">{u.email}</p>
                  <p className="text-xs text-slate-500">
                    잔액 {formatKRW(u.balance)} · 가입 {formatDateTime(u.created_at)}
                  </p>
                </div>
                <form
                  className="flex items-center gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    if (valid)
                      ask(`${u.email}에게 ${formatKRW(amount)}을 지급`, `/admin/users/${u.id}/grant`, { amount });
                  }}
                >
                  <input
                    className="input w-36 text-right text-sm"
                    inputMode="numeric"
                    aria-label={`${u.nickname} 지급액(원)`}
                    placeholder="지급액(원)"
                    value={amount}
                    onChange={(e) => setAmounts((a) => ({ ...a, [u.id]: e.target.value.replace(/\D/g, "") }))}
                  />
                  <button className="btn-ghost shrink-0" disabled={busy || !valid}>
                    지급
                  </button>
                </form>
                <button
                  className="btn-ghost"
                  disabled={busy || u.id === myId}
                  onClick={() =>
                    ask(`${u.email} 계정을 ${u.is_active ? "비활성화" : "활성화"}`, `/admin/users/${u.id}/active`, {
                      is_active: !u.is_active,
                    })
                  }
                >
                  {u.is_active ? "비활성화" : "활성화"}
                </button>
              </li>
            );
          })}
        </ul>
        {data && <Pager offset={search.offset} limit={LIMIT} total={data.total} onChange={(offset) => setSearch((s) => ({ ...s, offset }))} />}
      </div>
      <p className="text-sm text-slate-500">지급은 1회 최대 {formatKRW(MAX_GRANT)}이며 차감과 삭제는 지원하지 않습니다.</p>
    </>
  );
}
