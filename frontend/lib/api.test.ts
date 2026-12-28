import assert from "node:assert/strict";
import { test } from "node:test";
import { toApiError } from "./api.ts";

test("429는 Retry-After 초를 안내한다", () => {
  const error = toApiError(429, { detail: { code: "RATE_LIMITED", message: "x" } }, "30");
  assert.equal(error.code, "RATE_LIMITED");
  assert.equal(error.message, "요청이 너무 많습니다. 30초 뒤에 다시 시도해 주세요.");
  assert.equal(toApiError(429, null, null).message, "요청이 너무 많습니다. 잠시 뒤에 다시 시도해 주세요.");
});
