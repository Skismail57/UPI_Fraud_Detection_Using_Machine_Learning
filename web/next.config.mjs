/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  env: {
    NEXT_PUBLIC_API_BASE: process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000",
  },
  experimental: {
    // Tree-shake these barrel packages so each route only ships the icons,
    // chart parts and motion helpers it actually imports. Keeps section
    // switching fast by shrinking the per-route JS payload.
    optimizePackageImports: [
      "lucide-react",
      "recharts",
      "framer-motion",
      "@tanstack/react-query",
    ],
  },
};

export default nextConfig;
