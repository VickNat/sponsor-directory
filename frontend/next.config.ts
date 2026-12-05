import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  experimental: {
    // Vercel restores .next/cache between deploys, and a restored Turbopack cache once shipped the
    // previous deploy's stylesheet with new HTML (old fonts and colours on the live site). Builds
    // here are small: correctness over a warm cache.
    turbopackFileSystemCacheForBuild: false,
  },
  partialPrefetching: true,
  // One address for search engines: the old Vercel address sends everyone to landfall.works.
  async redirects() {
    return [{
      source: "/:path*",
      has: [{ type: "host", value: "sponsor-directory-ttju.vercel.app" }],
      destination: "https://landfall.works/:path*",
      permanent: true,
    }];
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
