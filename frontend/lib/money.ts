// 표시용 계산. 최종 검증은 서버가 한다.
const SCALE = 4; // 서버 금액은 NUMERIC(20,4)

/** Decimal 문자열을 1/10000 단위 정수로 바꿔 부동소수점 오차를 피한다. */
function toUnits(value: string): bigint {
  const [whole, fraction = ""] = value.split(".");
  return BigInt(whole + fraction.padEnd(SCALE, "0").slice(0, SCALE));
}

/** 거래 금액과 수수료 floor(price × quantity × 0.0005). 원 단위 정수로 반환한다. */
export function estimateOrder(price: string, quantity: number) {
  const units = toUnits(price) * BigInt(quantity);
  const unit = BigInt(10 ** SCALE);
  const amount = Number(units) / Number(unit);
  const fee = Number((units * BigInt(5)) / (BigInt(10_000) * unit));
  return { amount, fee };
}

/** floor(가용 잔액 / (현재가 × 1.0005)) */
export function maxBuyQuantity(available: string, price: string): number {
  const cost = toUnits(price) * BigInt(10_005);
  if (cost <= BigInt(0)) return 0;
  return Number((toUnits(available) * BigInt(10_000)) / cost);
}

/** 오늘(KST)에서 days일 전 날짜를 YYYY-MM-DD로 반환한다. */
export function kstDateDaysAgo(days: number, now = new Date()): string {
  const shifted = now.getTime() + 9 * 3_600_000 - days * 86_400_000;
  return new Date(shifted).toISOString().slice(0, 10);
}
