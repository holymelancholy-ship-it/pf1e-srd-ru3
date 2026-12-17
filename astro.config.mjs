import { defineConfig } from 'astro/config';
import { fileURLToPath } from 'url';
import fs from 'node:fs/promises';
import path from 'path';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const CONTENT_ROOT = path.resolve(__dirname, 'src', 'content');
const RU_ROOT = path.resolve(CONTENT_ROOT, 'RU');

function toSafeFsPath(absPath) {
  if (process.platform === 'win32' && !absPath.startsWith('\\\\?\\')) {
    return `\\\\?\\${absPath}`;
  }
  return absPath;
}

async function findFallbackJson(relUnderRu) {
  const parts = relUnderRu.split('/').filter(Boolean);
  if (parts.length < 3) return null;
  const [book, category, ...slugParts] = parts;
  const targetSlug = slugParts
    .join('/')
    .replace(/\.json$/i, '')
    .toLowerCase()
    .replace(/-/g, '_');

  const searchDir = path.resolve(RU_ROOT, book, category);
  if (!searchDir.startsWith(RU_ROOT + path.sep)) return null;

  async function walk(dir) {
    let entries;
    try {
      entries = await fs.readdir(toSafeFsPath(dir), { withFileTypes: true });
    } catch {
      return null;
    }
    for (const entry of entries) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) {
        const found = await walk(full);
        if (found) return found;
      } else if (entry.isFile() && entry.name.endsWith('.json')) {
        const relFromCat = path
          .relative(searchDir, full)
          .replace(/\\/g, '/')
          .replace(/\.json$/i, '')
          .toLowerCase()
          .replace(/-/g, '_');
        const stem = entry.name.replace(/\.json$/i, '').toLowerCase().replace(/-/g, '_');
        if (relFromCat === targetSlug || stem === targetSlug) {
          return path.relative(RU_ROOT, full).replace(/\\/g, '/');
        }
      }
    }
    return null;
  }

  return walk(searchDir);
}

async function resolveRuRelPath(rawRel) {
  const normalized = String(rawRel || '').replace(/\\/g, '/').replace(/^\/+/, '');
  let stripped = normalized.replace(/^RU\//i, '');
  if (!stripped.endsWith('.json') || stripped.includes('..')) {
    throw new Error('Разрешены только относительные пути .json внутри src/content/RU');
  }
  let ruAbs = path.resolve(RU_ROOT, stripped);
  if (!ruAbs.startsWith(RU_ROOT + path.sep)) {
    throw new Error('Выход за пределы src/content/RU запрещён');
  }
  try {
    await fs.access(toSafeFsPath(ruAbs));
  } catch {
    const matched = await findFallbackJson(stripped);
    if (matched) {
      stripped = matched;
      ruAbs = path.resolve(RU_ROOT, stripped);
    }
  }
  const engAbs = path.resolve(CONTENT_ROOT, 'ENG', stripped);
  return { relUnderRu: stripped, ruAbs, engAbs };
}

function schemaSignature(node) {
  if (Array.isArray(node)) return node.map(schemaSignature);
  if (node && typeof node === 'object') {
    const out = {};
    for (const key of Object.keys(node)) {
      out[key] = schemaSignature(node[key]);
    }
    return out;
  }
  return typeof node;
}

function localJsonEditorPlugin() {
  return {
    name: 'local-json-editor-api',
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const parsed = new URL(req.url || '/', 'http://localhost');
        if (
          parsed.pathname !== '/api/json-editor' &&
          parsed.pathname !== '/pf1e-srd-ru3/api/json-editor'
        ) {
          return next();
        }

        res.setHeader('Content-Type', 'application/json; charset=utf-8');
        try {
          if (req.method === 'GET') {
            const raw = parsed.searchParams.get('path') || '';
            const { relUnderRu, ruAbs, engAbs } = await resolveRuRelPath(raw);
            const ruRaw = await fs.readFile(toSafeFsPath(ruAbs), 'utf-8');
            let engData = null;
            try {
              const engRaw = await fs.readFile(toSafeFsPath(engAbs), 'utf-8');
              engData = JSON.parse(engRaw);
            } catch {
              engData = null;
            }
            res.statusCode = 200;
            res.end(
              JSON.stringify({
                path: `RU/${relUnderRu}`,
                ru: JSON.parse(ruRaw),
                eng: engData,
              })
            );
            return;
          }

          if (req.method === 'POST') {
            const chunks = [];
            for await (const chunk of req) chunks.push(chunk);
            const body = JSON.parse(Buffer.concat(chunks).toString('utf-8'));
            const { relUnderRu, ruAbs } = await resolveRuRelPath(String(body?.path || ''));
            const nextData = body?.data;
            const prevRaw = await fs.readFile(toSafeFsPath(ruAbs), 'utf-8');
            const prevData = JSON.parse(prevRaw);

            if (
              JSON.stringify(schemaSignature(prevData)) !==
              JSON.stringify(schemaSignature(nextData))
            ) {
              res.statusCode = 422;
              res.end(
                JSON.stringify({
                  error: 'Структура JSON изменилась — сохранение заблокировано',
                })
              );
              return;
            }

            await fs.writeFile(
              toSafeFsPath(ruAbs),
              `${JSON.stringify(nextData, null, 2)}\n`,
              'utf-8'
            );
            res.statusCode = 200;
            res.end(JSON.stringify({ ok: true, path: `RU/${relUnderRu}` }));
            return;
          }

          res.statusCode = 405;
          res.end(JSON.stringify({ error: 'Метод не поддерживается' }));
        } catch (err) {
          res.statusCode = 400;
          res.end(
            JSON.stringify({
              error: err instanceof Error ? err.message : 'Ошибка работы с JSON',
            })
          );
        }
      });
    },
  };
}

export default defineConfig({
  site: 'https://github.io',
  base: '/pf1e-srd-ru3',
  output: 'static',
  vite: {
    plugins: [localJsonEditorPlugin()],
    resolve: {
      alias: {
        '@components': path.resolve(__dirname, './src/components'),
        '@layouts': path.resolve(__dirname, './src/layouts'),
      },
    },
  },
});
