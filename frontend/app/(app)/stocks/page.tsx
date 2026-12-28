"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Empty, ErrorNote, Loading, Pager } from "@/components/ui";
import { useApi } from "@/hooks/use-api";
import type { Asset, Page } from "@/lib/types";

const LIMIT = 50;

export default function StocksPage() {
  const [input, setInput] = useState("");
  const [search, setSearch] = useState({ query: "", offset: 0 });

  // 입력할 때마다 요청하지 않도록 잠시 기다린다.
  useEffect(() => {
    const timer = setTimeout(
      () => setSearch((s) => (s.query === input.trim() ? s : { query: input.trim(), offset: 0 })),
      250,
    );
    return () => clearTimeout(timer);
  }, [input]);

  const { data, error, loading } = useApi<Page<Asset>>(
    `/assets?query=${encodeURIComponent(search.query)}&limit=${LIMIT}&offset=${search.offset}`,
  );

  return (
    <>
      <h1 className="text-xl font-bold">종목 검색</h1>
      <input
        className="input"
        type="search"
        aria-label="종목명 또는 종목 코드"
        placeholder="종목명 또는 종목 코드 (예: 삼성전자, 005930)"
        value={input}
        onChange={(e) => setInput(e.target.value)}
      />
      <ErrorNote error={error} />
      <div className="card">
        {loading && <Loading />}
        {data && data.items.length === 0 && <Empty>검색 결과가 없습니다.</Empty>}
        <ul className="divide-y divide-slate-100">
          {data?.items.map((asset) => (
            <li key={asset.symbol}>
              <Link href={`/stocks/${asset.symbol}`} className="flex items-center gap-3 py-3 hover:bg-slate-50">
                <span className="font-medium">{asset.name}</span>
                <span className="text-sm text-slate-500">
                  {asset.symbol} · {asset.market}
                </span>
                {!asset.is_active && <span className="text-sm text-slate-400">거래 불가</span>}
              </Link>
            </li>
          ))}
        </ul>
        {data && <Pager offset={search.offset} limit={LIMIT} total={data.total} onChange={(offset) => setSearch((s) => ({ ...s, offset }))} />}
      </div>
    </>
  );
}
