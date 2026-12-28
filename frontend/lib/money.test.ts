import assert from "node:assert/strict";
import { test } from "node:test";
import { estimateOrder, kstDateDaysAgo, maxBuyQuantity } from "./money.ts";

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
