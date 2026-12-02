import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  /* config options here */
  // This app is fully auth-gated and client-driven (no cached/static content
  // to prerender), so the Cache Components / instant-navigation machinery
  // only adds build-time validation noise — classic rendering is correct here.
  cacheComponents: false,
  partialPrefetching: false,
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
