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
async function listBooksAndCategories() {
  const books = new Set();
  const categories = new Set();
  const subDirsMap = new Map();

  for (const langDir of ['ENG', 'RU']) {
    const langRoot = path.resolve(CONTENT_ROOT, langDir);
    let bookEntries = [];
    try {
      bookEntries = await fs.readdir(toSafeFsPath(langRoot), { withFileTypes: true });
    } catch {
      continue;
    }
    for (const b of bookEntries) {
      if (!b.isDirectory()) continue;
      books.add(b.name);
      let catEntries = [];
      try {
        catEntries = await fs.readdir(toSafeFsPath(path.join(langRoot, b.name)), {
          withFileTypes: true,
        });
      } catch {
        continue;
      }
      for (const c of catEntries) {
        if (!c.isDirectory()) continue;
        categories.add(c.name);
        if (!subDirsMap.has(c.name)) subDirsMap.set(c.name, new Set());
        let subEntries = [];
        try {
          subEntries = await fs.readdir(toSafeFsPath(path.join(langRoot, b.name, c.name)), {
            withFileTypes: true,
          });
        } catch {
          continue;
        }
        for (const s of subEntries) {
          if (s.isDirectory()) subDirsMap.get(c.name).add(s.name);
        }
      }
    }
  }

  const subDirsByCategory = {};
  for (const [cat, set] of subDirsMap.entries()) {
    subDirsByCategory[cat] = Array.from(set).sort();
  }

  return {
    books: Array.from(books).sort(),
    categories: Array.from(categories).sort(),
    subDirsByCategory,
  };
}

function emptyLike(node) {
  if (Array.isArray(node)) return [];
  if (node && typeof node === 'object') {
    const out = {};
    for (const [k, v] of Object.entries(node)) {
      out[k] = emptyLike(v);
    }
    return out;
  }
  if (typeof node === 'number') return 0;
  if (typeof node === 'boolean') return false;
  return '';
}

async function findSampleTemplate(category, preferredBook, subDir) {
  const roots = [path.resolve(CONTENT_ROOT, 'ENG'), RU_ROOT];
  const findFirstJson = async (dir) => {
    let entries;
    try {
      entries = await fs.readdir(toSafeFsPath(dir), { withFileTypes: true });
    } catch {
      return null;
    }
    for (const entry of entries) {
      const full = path.join(dir, entry.name);
      if (entry.isFile() && entry.name.endsWith('.json')) return full;
      if (entry.isDirectory()) {
        const nested = await findFirstJson(full);
        if (nested) return nested;
      }
    }
    return null;
  };

  const relCandidates = subDir ? [path.join(category, subDir), category] : [category];

  for (const relTarget of relCandidates) {
    for (const root of roots) {
      if (preferredBook) {
        const direct = await findFirstJson(path.join(root, preferredBook, relTarget));
        if (direct) return JSON.parse(await fs.readFile(toSafeFsPath(direct), 'utf-8'));
      }
      let books = [];
      try {
        books = await fs.readdir(toSafeFsPath(root), { withFileTypes: true });
      } catch {
        continue;
      }
      for (const b of books) {
        if (!b.isDirectory()) continue;
        const hit = await findFirstJson(path.join(root, b.name, relTarget));
        if (hit) return JSON.parse(await fs.readFile(toSafeFsPath(hit), 'utf-8'));
      }
    }
  }
  return { name: '', engName: '', type: category, source: '', description: '', body: '', sections: [] };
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
          if (req.method === 'GET' && parsed.searchParams.get('meta') === '1') {
            const meta = await listBooksAndCategories();
            res.statusCode = 200;
            res.end(JSON.stringify(meta));
            return;
          }

          if (req.method === 'PUT') {
            const chunks = [];
            for await (const chunk of req) chunks.push(chunk);
            const body = JSON.parse(Buffer.concat(chunks).toString('utf-8'));

            const cleanSlug = (v) =>
              String(v || '')
                .trim()
                .toLowerCase()
                .replace(/['’]/g, '')
                .replace(/[^a-z0-9а-яё]+/gi, '_')
                .replace(/_+/g, '_')
                .replace(/^_|_$/g, '');

            const book = cleanSlug(body?.book);
            const category = cleanSlug(body?.category);
            const subDir = String(body?.subDir || '')
              .split('/')
              .map(cleanSlug)
              .filter(Boolean)
              .join('/');
            const nameRu = String(body?.name || '').trim();
            const engName = String(body?.engName || '').trim();
            const stem = cleanSlug(body?.slug || engName || nameRu);
            const source = String(body?.source || book.replace(/_/g, ' ')).trim();
            const translator = String(body?.translator || '').trim();

            if (!book || !category || !stem) {
              res.statusCode = 400;
              res.end(JSON.stringify({ error: 'Заполни книгу, тип и имя файла (slug)' }));
              return;
            }

            const relUnderRu = [book, category, subDir, `${stem}.json`].filter(Boolean).join('/');
            const ruAbs = path.resolve(RU_ROOT, relUnderRu);
            if (!ruAbs.startsWith(RU_ROOT + path.sep)) {
              res.statusCode = 400;
              res.end(JSON.stringify({ error: 'Недопустимый путь' }));
              return;
            }

            try {
              await fs.access(toSafeFsPath(ruAbs));
              res.statusCode = 409;
              res.end(JSON.stringify({ error: `Файл уже существует: RU/${relUnderRu}` }));
              return;
            } catch {
              // Файла нет — создаём
            }

            const sample = await findSampleTemplate(category, book, subDir);
            const doc = emptyLike(sample);
            doc.name = nameRu || engName;
            if ('engName' in doc || engName) doc.engName = engName;
            doc.type = typeof sample?.type === 'string' && sample.type ? sample.type : category;
            if (subDir && 'subtype' in doc) doc.subtype = subDir;
            doc.source = source;
            if (translator) doc.translator = translator;

            await fs.mkdir(toSafeFsPath(path.dirname(ruAbs)), { recursive: true });
            await fs.writeFile(toSafeFsPath(ruAbs), `${JSON.stringify(doc, null, 2)}\n`, 'utf-8');

            res.statusCode = 201;
            res.end(JSON.stringify({ ok: true, path: `RU/${relUnderRu}` }));
            return;
          }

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
