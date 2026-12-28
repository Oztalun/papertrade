"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ErrorNote } from "@/components/ui";
import { request } from "@/lib/api";

export function AuthForm({ mode }: { mode: "login" | "signup" }) {
  const router = useRouter();
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  const signup = mode === "signup";

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    setError(null);
    try {
      await request(`/auth/${mode}`, { method: "POST", body });
      router.replace("/");
    } catch (e) {
      setError(e as Error);
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-sm px-4 py-16">
      <h1 className="text-2xl font-bold">PaperTrade</h1>
      <p className="mt-1 mb-6 text-sm text-slate-500">가상 캐시로 하는 모의 투자. 실제 투자 서비스가 아닌 Mock 시세 데모이며 실제 돈은 쓰지 않습니다.</p>
      <form onSubmit={submit} className="card space-y-4">
        <h2 className="font-semibold">{signup ? "회원가입" : "로그인"}</h2>
        <label className="block text-sm">
          이메일
          <input className="input mt-1" name="email" type="email" autoComplete="email" required />
        </label>
        <label className="block text-sm">
          비밀번호{signup && " (8자 이상)"}
          <input
            className="input mt-1"
            name="password"
            type="password"
            minLength={signup ? 8 : undefined}
            autoComplete={signup ? "new-password" : "current-password"}
            required
          />
        </label>
        {signup && (
          <label className="block text-sm">
            닉네임
            <input className="input mt-1" name="nickname" autoComplete="nickname" required />
          </label>
        )}
        <ErrorNote error={error} />
        <button className="btn w-full" disabled={busy}>
          {signup ? "가입하기" : "로그인"}
        </button>
      </form>
      <p className="mt-4 text-center text-sm">
        <Link className="underline" href={signup ? "/login" : "/signup"}>
          {signup ? "이미 계정이 있으면 로그인" : "계정이 없으면 회원가입"}
        </Link>
      </p>
      <p className="mt-2 text-center text-xs text-slate-500">
        <Link className="underline" href="/policy">
          이용 정책 및 면책 안내
        </Link>
      </p>
    </main>
  );
}
