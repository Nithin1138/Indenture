import type { NextConfig } from "next";

const apiOrigin = process.env.INDENTURE_API_ORIGIN ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${apiOrigin}/api/v1/:path*`,
      },
      {
        source: "/openapi.json",
        destination: `${apiOrigin}/openapi.json`,
      },
      {
        source: "/docs",
        destination: `${apiOrigin}/docs`,
      },
    ];
  },
};

export default nextConfig;
