/** @type {import('next').NextConfig} */
const nextConfig = {
  // 後端位址用環境變數，預設本機 8000。Docker 化時（Day 26）改成 service 名稱。
  env: {
    NEXT_PUBLIC_API_BASE: process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000",
  },
  // Day 26: standalone output for Docker
  output: "standalone",
};
export default nextConfig;
