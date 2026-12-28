const number = new Intl.NumberFormat("ko-KR", { maximumFractionDigits: 2 });
const dateTime = new Intl.DateTimeFormat("ko-KR", {
  timeZone: "Asia/Seoul",
  dateStyle: "short",
  timeStyle: "medium",
});

type Value = string | number | null | undefined;

export const formatNumber = (value: Value) => (value == null ? "—" : number.format(Number(value)));
export const formatKRW = (value: Value) => (value == null ? "—" : `${formatNumber(value)}원`);
export const formatUSD = (value: Value) =>
  value == null ? "—" : `${Number(value).toLocaleString("ko-KR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} USD`;
export const formatDateTime = (iso: string | null) => (iso ? dateTime.format(new Date(iso)) : "—");

export function formatSigned(value: Value, suffix = "원") {
  if (value == null) return "—";
  const n = Number(value);
  return `${n > 0 ? "+" : ""}${number.format(n)}${suffix}`;
}

/** 국내 관례: 상승 빨강, 하락 파랑. */
export function signColor(value: Value) {
  const n = Number(value ?? 0);
  return n > 0 ? "text-red-600" : n < 0 ? "text-blue-600" : "";
}
