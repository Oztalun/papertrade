import { formatSigned, signColor } from "@/lib/format";

export function ErrorNote({ error }: { error?: { message: string } | null }) {
  if (!error) return null;
  return (
    <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm whitespace-pre-line text-red-700">
      {error.message}
    </p>
  );
}

export const Loading = () => <p className="text-sm text-slate-500">불러오는 중…</p>;
export const Empty = ({ children }: { children: React.ReactNode }) => (
  <p className="py-8 text-center text-sm text-slate-500">{children}</p>
);

export function Signed({ value, suffix }: { value: string | number | null; suffix?: string }) {
  return <span className={signColor(value)}>{formatSigned(value, suffix)}</span>;
}

export function Stat({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="card">
      <p className="text-sm text-slate-500">{label}</p>
      <p className="mt-1 text-xl font-semibold">{children}</p>
    </div>
  );
}

export const SideLabel = ({ side }: { side: "BUY" | "SELL" }) => (
  <span className={side === "BUY" ? "text-red-600" : "text-blue-600"}>{side === "BUY" ? "매수" : "매도"}</span>
);

export function Pager({
  offset,
  limit,
  total,
  onChange,
}: {
  offset: number;
  limit: number;
  total: number;
  onChange: (offset: number) => void;
}) {
  if (total <= limit && offset === 0) return null;
  return (
    <div className="mt-3 flex items-center justify-end gap-3 text-sm">
      <button className="btn-ghost" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - limit))}>
        이전
      </button>
      <span>
        {Math.floor(offset / limit) + 1} / {Math.max(1, Math.ceil(total / limit))}
      </span>
      <button className="btn-ghost" disabled={offset + limit >= total} onClick={() => onChange(offset + limit)}>
        다음
      </button>
    </div>
  );
}
