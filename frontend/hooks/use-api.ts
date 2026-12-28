"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, request } from "@/lib/api";

/** GET 요청 상태. intervalMs를 주면 주기적으로 다시 조회하고, 실패해도 마지막 값을 유지한다. */
export function useApi<T>(path: string, intervalMs?: number) {
  const [state, setState] = useState<{ path: string; data?: T; error?: ApiError }>({ path });
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      try {
        const data = await request<T>(path, { signal: controller.signal });
        setState({ path, data });
      } catch (error) {
        if (controller.signal.aborted) return;
        setState((previous) => ({
          path,
          data: previous.path === path ? previous.data : undefined,
          error: error as ApiError,
        }));
      }
      if (intervalMs && !controller.signal.aborted) timer = setTimeout(load, intervalMs);
    };
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, intervalMs, version]);

  const reload = useCallback(() => setVersion((v) => v + 1), []);
  const current = state.path === path ? state : undefined;
  return {
    data: current?.data,
    error: current?.error,
    loading: !current?.data && !current?.error,
    reload,
  };
}
