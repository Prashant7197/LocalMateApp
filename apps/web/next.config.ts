import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  // A separate directory lets CI and local verification avoid an active dev-server cache.
  distDir: process.env.NEXT_DIST_DIR ?? '.next',
};

export default nextConfig;
