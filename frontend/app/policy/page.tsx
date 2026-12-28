import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "이용 정책 및 면책 안내 · PaperTrade" };

const sections = [
  {
    title: "실제 투자 서비스가 아닙니다",
    items: [
      "PaperTrade는 가상 캐시를 사용하는 모의 투자 서비스입니다.",
      "실제 증권 주문, 현금 입출금, 수익 지급 기능은 제공하지 않습니다.",
      "가상 캐시와 평가 금액, 랭킹은 금전적 가치가 없습니다.",
    ],
  },
  {
    title: "시세와 환율",
    items: [
      "공개 데모는 Mock(가상) 시세와 환율로 동작합니다. 실제 시장 가격이 아닙니다.",
      "화면의 시세는 지연되거나 갱신에 실패한 마지막 값일 수 있습니다.",
      "투자 정보를 제공하거나 투자를 권유하지 않습니다. 이 결과를 실제 투자 판단에 사용하지 마세요.",
    ],
  },
  {
    title: "실제 시장과 다른 점",
    items: [
      "호가 스프레드, 슬리피지, 체결 수량 제한, 증권거래세, 배당을 반영하지 않습니다.",
      "주식 분할, 병합, 상장폐지 같은 기업 활동은 자동으로 반영하지 않습니다.",
      "지정가 대기 주문은 주기적으로 확인하므로 잠깐 닿은 가격에는 체결되지 않을 수 있습니다.",
    ],
  },
  {
    title: "계정과 개인정보",
    items: [
      "가입할 때 이메일, 비밀번호, 닉네임을 받습니다.",
      "랭킹에는 닉네임, 총자산, 수익률이 다른 사용자에게 공개됩니다.",
      "데모 서비스이므로 다른 곳에서 쓰는 비밀번호는 사용하지 마세요.",
      "요청이 많으면 일시적으로 제한할 수 있고, 관리자가 계정을 비활성화할 수 있습니다.",
    ],
  },
];

export default function PolicyPage() {
  return (
    <main className="mx-auto max-w-2xl space-y-4 px-4 py-8">
      <h1 className="text-xl font-bold">이용 정책 및 면책 안내</h1>
      {sections.map((s) => (
        <section key={s.title} className="card">
          <h2 className="mb-2 font-semibold">{s.title}</h2>
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {s.items.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>
      ))}
      <Link className="btn-ghost inline-block" href="/">
        PaperTrade로 돌아가기
      </Link>
    </main>
  );
}
