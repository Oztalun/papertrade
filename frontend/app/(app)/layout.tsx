"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ErrorNote, Loading } from "@/components/ui";
import { useApi } from "@/hooks/use-api";
import { NOTIFICATIONS_CHANGED_EVENT, request, UNAUTHORIZED_EVENT } from "@/lib/api";
import type { NotificationPage, User } from "@/lib/types";

const links = [
  { href: "/", label: "대시보드" },
  { href: "/stocks", label: "종목" },
  { href: "/watchlist", label: "관심 종목" },
  { href: "/orders", label: "주문" },
  { href: "/fx", label: "환전" },
  { href: "/trades", label: "거래 내역" },
  { href: "/rankings", label: "랭킹" },
  { href: "/notifications", label: "알림" },
];

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [logoutError, setLogoutError] = useState<Error | null>(null);

  useEffect(() => {
    const toLogin = () => router.replace("/login");
    window.addEventListener(UNAUTHORIZED_EVENT, toLogin);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, toLogin);
  }, [router]);

  const { data: user, error } = useApi<User>("/auth/me");

  // 읽지 않은 수는 30초마다, 알림을 읽으면 바로 다시 조회한다.
  const { data: notifications, reload: reloadUnread } = useApi<NotificationPage>(
    "/notifications?unread_only=true&limit=1",
    30_000,
  );
  useEffect(() => {
    window.addEventListener(NOTIFICATIONS_CHANGED_EVENT, reloadUnread);
    return () => window.removeEventListener(NOTIFICATIONS_CHANGED_EVENT, reloadUnread);
  }, [reloadUnread]);
  const unread = notifications?.unread_count ?? 0;

  async function logout() {
    try {
      await request("/auth/logout", { method: "POST" });
      router.replace("/login");
    } catch (e) {
      setLogoutError(e as Error);
    }
  }

  if (!user) {
    return (
      <main className="mx-auto max-w-5xl px-4 py-8">
        {error && error.status !== 401 ? <ErrorNote error={error} /> : <Loading />}
      </main>
    );
  }

  return (
    <>
      <header className="border-b border-slate-200 bg-white">
        <nav className="mx-auto flex max-w-5xl flex-wrap items-center gap-1 px-4 py-3">
          <span className="font-bold">PaperTrade</span>
          <span className="mr-3 ml-auto max-w-40 truncate text-sm text-slate-500">{user.nickname}</span>
          <button className="btn-ghost" onClick={logout}>
            로그아웃
          </button>
          {/* 메뉴가 많아 이름·로그아웃 아래 줄에 둔다. */}
          <div className="flex w-full flex-wrap gap-1 pt-1">
            {[...links, ...(user.is_admin ? [{ href: "/admin", label: "관리자" }] : [])].map(({ href, label }) => (
              <Link
                key={href}
                href={href}
                className="tab aria-[current=page]:bg-slate-900 aria-[current=page]:text-white"
                aria-current={(href === "/" ? pathname === "/" : pathname.startsWith(href)) ? "page" : undefined}
              >
                {label}
                {href === "/notifications" && unread > 0 && (
                  <span className="ml-1 rounded-full bg-red-600 px-1.5 text-xs text-white">
                    {unread > 99 ? "99+" : unread}
                    <span className="sr-only">개 읽지 않음</span>
                  </span>
                )}
              </Link>
            ))}
          </div>
        </nav>
      </header>
      <main className="mx-auto max-w-5xl space-y-4 px-4 py-6">
        <ErrorNote error={logoutError} />
        {children}
      </main>
      <footer className="mx-auto max-w-5xl px-4 pb-8 text-xs text-slate-400">
        모의 투자 서비스입니다. 시세는 지연될 수 있으며 투자 정보를 제공하지 않습니다.
      </footer>
    </>
  );
}
