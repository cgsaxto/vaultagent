import { dirname } from "node:path";
import { fileURLToPath } from "node:url";

const projectRoot = dirname(fileURLToPath(import.meta.url));

/** @type {import('next').NextConfig} */
const nextConfig = {
  // Browser-visible backend origin; production must set an approved public origin.
  env: {
    NEXT_PUBLIC_API_BASE: process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000",
  },
  output: "standalone",
  // Keep Turbopack inside this package even when a parent directory contains an
  // unrelated lockfile. This makes local, CI, Docker, and fresh-clone builds
  // resolve the same source boundary.
  turbopack: {
    root: projectRoot,
  },
};
export default nextConfig;
