import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto max-w-sm space-y-4 px-4 py-16 text-center">
      <h1 className="text-xl font-bold">없는 화면입니다</h1>
      <Link className="btn inline-block" href="/">
        처음으로
      </Link>
    </main>
  );
}
