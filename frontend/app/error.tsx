"use client"; // Error boundaries must be Client Components

export default function ErrorPage({ retry }: { error: unknown; retry: () => void }) {
  return (
    <main className="mx-auto max-w-sm space-y-4 px-4 py-16 text-center">
      <h1 className="text-xl font-bold">화면을 표시하지 못했습니다</h1>
      <p className="text-sm text-slate-500">잠시 뒤에 다시 시도해 주세요.</p>
      <button className="btn" onClick={() => retry()}>
        다시 시도
      </button>
    </main>
  );
}
