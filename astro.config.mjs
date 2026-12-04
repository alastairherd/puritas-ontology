import { defineConfig } from 'astro/config';

const url = process.env.PAGES_URL ? new URL(process.env.PAGES_URL) : undefined;

export default defineConfig({
  output: 'static',
  site: url?.origin,
  base: url?.pathname ?? '/',
  trailingSlash: 'always',
  devToolbar: { enabled: false },
  vite: { server: { watch: { ignored: ['**/.generated/**'] } } },
});
