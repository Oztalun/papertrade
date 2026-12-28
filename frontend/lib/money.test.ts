import assert from "node:assert/strict";
import { test } from "node:test";
import {
  estimateExchange,
  estimateOrder,
  exceedsCash,
  kstDateDaysAgo,
  maxBuyQuantity,
  priceLimits,
  stepPrice,
  tickSize,
} from "./money.ts";

test("수수료는 거래 금액의 0.05%, 원 미만 절사", () => {
  assert.deepEqual(estimateOrder("71300", 3), { amount: 213900, fee: 106 });
  assert.deepEqual(estimateOrder("1999", 1), { amount: 1999, fee: 0 });
  assert.deepEqual(estimateOrder("2000.0000", 1), { amount: 2000, fee: 1 });
});

test("매수 가능 수량은 수수료를 포함해 내림", () => {
  assert.equal(maxBuyQuantity("100000000", "10000"), 9995);
  assert.equal(maxBuyQuantity("10005.0000", "10000"), 1);
  assert.equal(maxBuyQuantity("10004.9999", "10000"), 0);
  assert.equal(maxBuyQuantity("1000", "0"), 0);
});

test("날짜 범위는 KST 기준", () => {
  const now = new Date("2026-12-27T15:30:00Z"); // KST 12-28 00:30
  assert.equal(kstDateDaysAgo(0, now), "2026-12-28");
  assert.equal(kstDateDaysAgo(30, now), "2026-11-28");
});

test("매수 총액은 수수료를 포함해 가용 캐시와 비교", () => {
  assert.equal(exceedsCash("10005.0000", "10000", 1), false);
  assert.equal(exceedsCash("10004.9999", "10000", 1), true);
});

test("호가 단위 경계", () => {
  const cases = [
    [1999, 1], [2000, 5], [4999, 5], [5000, 10], [19999, 10], [20000, 50], [49999, 50],
    [50000, 100], [199999, 100], [200000, 500], [499999, 500], [500000, 1000],
  ];
  for (const [price, tick] of cases) assert.equal(tickSize(price), tick, `${price}`);
});

test("가격은 호가 단위씩 오르내리고 경계에서는 아래 구간 단위를 쓴다", () => {
  assert.equal(stepPrice(1999, 1), 2000);
  assert.equal(stepPrice(2000, 1), 2005);
  assert.equal(stepPrice(2000, -1), 1999);
  assert.equal(stepPrice(50000, -1), 49950);
  assert.equal(stepPrice(71337, 1), 71400);
  assert.equal(stepPrice(71337, -1), 71300);
  assert.equal(stepPrice(1, -1), 0);
});

test("가격 제한폭은 전일 종가의 ±30% 안쪽 호가", () => {
  // 전일 종가 71,000 → 49,700 ~ 92,300
  assert.deepEqual(priceLimits("71300", "300"), { min: 49700, max: 92300 });
  // 전일 종가 9,999 → ceil 7,000, floor 12,998 → 호가 10원
  assert.deepEqual(priceLimits("9989.0000", "-10.0000"), { min: 7000, max: 12990 });
});

test("환전 수수료 0.1%와 받는 금액은 통화 단위에서 절사", () => {
  assert.deepEqual(estimateExchange("KRW", "1000000", "1400"), { fee: 1000, received: 713.57 });
  assert.deepEqual(estimateExchange("USD", "100.55", "1400.5"), { fee: 0.1, received: 140680 });
  assert.deepEqual(estimateExchange("KRW", "14", "1400"), { fee: 0, received: 0.01 });
  assert.deepEqual(estimateExchange("KRW", "13", "1400"), { fee: 0, received: 0 });
});

test("원화보다 큰 달러 환전도 오차 없이 계산", () => {
  assert.deepEqual(estimateExchange("USD", "0.29", "1000"), { fee: 0, received: 290 });
});
