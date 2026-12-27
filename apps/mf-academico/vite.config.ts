import react from '@vitejs/plugin-react';
import type { Plugin } from 'vite';
import { defineConfig } from 'vitest/config';

// react-router keeps its framework-mode route loader in the bundle even with only BrowserRouter
// (Link.displayName retains Link). It is unreachable here, but the published script may not contain
// import(): what it loads would carry no integrity (R15). tests/unit/build.test.ts guards this.
function noRouteModuleImport(): Plugin {
  return {
    name: 'no-route-module-import',
    apply: 'build',
    transform(code, id) {
      if (!/react-router\/.*\/ssr\/routeModules\.js$/.test(id)) return;
      return code.replace(
        /import\(\s*(?:\/\*[\s\S]*?\*\/\s*)*route\.module\s*\)/,
        'Promise.reject(new Error("framework mode is not supported"))',
      );
    },
  };
}

export default defineConfig(({ command }) => ({
  base: '/mf/academico/',
  plugins: [react(), noRouteModuleImport()],
  // @tesis/graphql-client is linked source: resolve its peers from this app's node_modules.
  resolve: { preserveSymlinks: true },
  // Library mode keeps process.env.NODE_ENV unless it is defined, and browsers have no process.
  define: command === 'build' ? { 'process.env.NODE_ENV': JSON.stringify('production') } : {},
  build: {
    // contracts/manifiesto.md: one hashed JS named mf-academico.<hash>.js, without chunks.
    lib: { entry: { 'mf-academico': 'src/main.tsx' }, formats: ['es'] },
    rolldownOptions: {
      output: { entryFileNames: '[name].[hash].js', codeSplitting: false, minify: true },
    },
  },
  test: {
    environment: 'jsdom',
    server: { deps: { inline: ['@tesis/graphql-client'] } },
    setupFiles: ['./tests/setup.ts'],
    include: ['tests/unit/**/*.test.{ts,tsx}'],
  },
}));
