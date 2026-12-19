import { defineConfig } from 'astro/config';
import Database from 'better-sqlite3';
import path from 'node:path';

function localDbEditorPlugin() {
  const dbPath = path.resolve(process.cwd(), 'data', 'translations.db');
  const toSlug = (raw, fb = 'entry') =>
    String(raw || '')
      .trim()
      .replace(/([a-z0-9])([A-Z])/g, '$1_$2')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, '_')
      .replace(/^_+|_+$/g, '') || fb;

  const send = (res, status, data) => {
    res.statusCode = status;
    res.setHeader('Content-Type', 'application/json; charset=utf-8');
    res.end(JSON.stringify(data));
  };

  return {
    name: 'local-db-editor',
    configureServer(server) {
      server.middlewares.use(async (req, res, next) => {
        const rawUrl = req.url || '';
        const cleanUrl = rawUrl.replace(/^\/pf1e-srd-ru3/, '');
        if (!cleanUrl.startsWith('/api/db-editor')) return next();

        const url = new URL(cleanUrl, 'http://localhost');
        try {
          if (req.method === 'GET') {
            const key = url.searchParams.get('key') || '';
            const slug = toSlug(url.searchParams.get('slug') || '');
            const cat = toSlug(url.searchParams.get('category') || '');
            const db = new Database(dbPath, { readonly: true });
            try {
              let row = key
                ? db.prepare('SELECT * FROM translations WHERE source_key = ?').get(key)
                : null;
              if (!row && cat && slug) {
                const candidates = db
                  .prepare('SELECT * FROM translations WHERE LOWER(entity_type) = ?')
                  .all(cat);
                row =
                  candidates.find(
                    (r) =>
                      toSlug(r.alias) === slug ||
                      toSlug(r.name_en) === slug ||
                      toSlug(r.source_key) === slug
                  ) || null;
              }
              return send(res, 200, { row });
            } finally {
              db.close();
            }
          }

          if (req.method === 'POST' || req.method === 'PUT') {
            const chunks = [];
            for await (const ch of req) chunks.push(ch);
            const payload = JSON.parse(Buffer.concat(chunks).toString('utf-8') || '{}');

            const category = toSlug(payload.entity_type || 'feat', 'feat');
            const book = toSlug(payload.source_book || 'other', 'other');
            const alias = toSlug(payload.alias || payload.name_en || payload.name_ru || 'entry');
            const sourceKey =
              String(payload.source_key || '').trim() || `custom://${category}/${alias}`;
            const now = new Date().toISOString().replace(/\.\d+Z$/, 'Z');

            const db = new Database(dbPath);
            try {
              db.prepare(
                `INSERT INTO translations
                   (source_key, source_book, entity_type, alias, name_en, name_ru, body_ru, translator, status, updated_at)
                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'verified', ?)
                 ON CONFLICT(source_key) DO UPDATE SET
                   source_book = excluded.source_book,
                   entity_type = excluded.entity_type,
                   alias = excluded.alias,
                   name_en = excluded.name_en,
                   name_ru = excluded.name_ru,
                   body_ru = excluded.body_ru,
                   translator = excluded.translator,
                   status = 'verified',
                   updated_at = excluded.updated_at`
              ).run(
                sourceKey,
                book,
                category,
                alias,
                String(payload.name_en || '').trim(),
                String(payload.name_ru || '').trim(),
                String(payload.body_ru || '').trim(),
                String(payload.translator || '').trim(),
                now
              );
            } finally {
              db.close();
            }

            return send(res, 200, {
              ok: true,
              source_key: sourceKey,
              url: `/RU/${book}/${category}/${alias}`,
            });
          }

          return send(res, 405, { error: 'Method not allowed' });
        } catch (err) {
          return send(res, 500, { error: String(err?.message || err) });
        }
      });
    },
  };
}

export default defineConfig({
  base: '/pf1e-srd-ru3',
  vite: {
    plugins: [localDbEditorPlugin()],
  },
});
