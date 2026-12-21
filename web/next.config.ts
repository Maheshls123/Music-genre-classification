import type { NextConfig } from "next";

const backendOrigin = process.env.ACOUSTIC_BACKEND_URL || "http://127.0.0.1:5000";

const nextConfig: NextConfig = {
  images: {
    unoptimized: true,
  },
  async rewrites() {
    return [
      {
        source: "/uploads/:path*",
        destination: `${backendOrigin}/uploads/:path*`,
      },
      {
        source: "/dataset-audio/:path*",
        destination: `${backendOrigin}/dataset-audio/:path*`,
      },
    ];
  },
};

export default nextConfig;
