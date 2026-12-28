import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // 백엔드 쿠키를 같은 출처로 쓰기 위해 /api를 프록시한다. (docs/api-specification.md)
  async rewrites() {
    return [{ source: "/api/:path*", destination: "http://localhost:8000/api/:path*" }];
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
