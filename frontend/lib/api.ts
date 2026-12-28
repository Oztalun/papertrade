export const UNAUTHORIZED_EVENT = "papertrade:unauthorized";
export const NOTIFICATIONS_CHANGED_EVENT = "papertrade:notifications-changed";

export class ApiError extends Error {
  status: number;
  code: string | null;

  constructor(status: number, code: string | null, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

/** 오류 본문 3가지를 처리한다: {code, message}, FastAPI 422 배열, 문자열 detail. */
export function toApiError(status: number, body: unknown, retryAfter?: string | null): ApiError {
  if (status === 429) {
    const seconds = Number(retryAfter);
    const wait = seconds > 0 ? `${Math.ceil(seconds)}초 뒤에` : "잠시 뒤에";
    return new ApiError(status, "RATE_LIMITED", `요청이 너무 많습니다. ${wait} 다시 시도해 주세요.`);
  }
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (Array.isArray(detail)) {
    const messages = detail.map((d: { loc?: unknown[]; msg?: string }) =>
      [d.loc?.at(-1), d.msg].filter(Boolean).join(": "),
    );
    return new ApiError(status, "VALIDATION_ERROR", messages.join("\n"));
  }
  if (typeof detail === "string") return new ApiError(status, null, detail);
  const { code, message } = (detail ?? {}) as { code?: string; message?: string };
  return new ApiError(
    status,
    code ?? null,
    message ?? `요청을 처리하지 못했습니다. (HTTP ${status})`,
  );
}

export async function request<T>(
  path: string,
  options: { method?: "GET" | "POST" | "PUT" | "DELETE"; body?: unknown; signal?: AbortSignal } = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method: options.method ?? "GET",
      headers: options.body ? { "Content-Type": "application/json" } : undefined,
      body: options.body ? JSON.stringify(options.body) : undefined,
      signal: options.signal,
      cache: "no-store",
    });
  } catch (error) {
    if (options.signal?.aborted) throw error;
    throw new ApiError(0, null, "서버에 연결하지 못했습니다.");
  }

  if (response.status === 204) return undefined as T;
  const body: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    // 로그인 실패(401 INVALID_CREDENTIALS)는 화면에서 그대로 보여준다.
    if (response.status === 401 && path !== "/auth/login") {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    }
    throw toApiError(response.status, body, response.headers.get("Retry-After"));
  }
  return body as T;
}
