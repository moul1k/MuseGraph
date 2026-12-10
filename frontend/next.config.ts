import type { NextConfig } from 'next';

const repositoryName = 'MuseGraph';
const isGitHubPages = process.env.GITHUB_ACTIONS === 'true';
const basePath = isGitHubPages ? `/${repositoryName}` : '';

const nextConfig: NextConfig = {
  agentRules: false,
  output: 'export',
  images: { unoptimized: true },
  trailingSlash: true,
  basePath,
  env: { NEXT_PUBLIC_MUSEGRAPH_BASE_PATH: basePath },
  assetPrefix: isGitHubPages ? `/${repositoryName}/` : '',
};

export default nextConfig;
