import type { NextConfig } from "next";

// rewrites는 빌드 시점에 확정되므로 값을 바꾸면 다시 빌드해야 한다.
const backendUrl = (process.env.BACKEND_URL || "http://localhost:8000").replace(/\/+$/, "");

const nextConfig: NextConfig = {
  // 백엔드 쿠키를 같은 출처로 쓰기 위해 /api를 프록시한다. (docs/api-specification.md)
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backendUrl}/api/:path*` }];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
