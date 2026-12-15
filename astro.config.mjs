import { defineConfig } from 'astro/config';
import { fileURLToPath } from 'url';
import path from 'path';

// Создаём __dirname вручную для ES-модулей
const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

export default defineConfig({
  site: 'https://holymelancholy-ship-it.github.io',
  base: '/pf1e-srd-ru3',
  output: 'static',
  vite: {
    resolve: {
      alias: {
        '@components': path.resolve(__dirname, './src/components'),
        '@layouts': path.resolve(__dirname, './src/layouts'),
      },
    },
  },
});