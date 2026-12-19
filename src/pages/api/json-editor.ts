import type { APIRoute } from 'astro';
import Database from 'better-sqlite3';
import fs from 'node:fs';
import path from 'node:path';
import {
  getDbHomeRows,
  getDbSearchIndex,
  normalizeBookSlug,
} from '../../lib/psrdDb.ts';

export const prerender = false;

const DATA_DIR =
  process.env.PF_DATA_DIR ?? path.resolve(process.cwd(), 'data');
const TRANSLATIONS_DB = path.join(DATA_DIR, 'translations.db');

function toSlug(raw: string, fallback = 'entry'): string {
  const s = (raw || '')
    .trim()
    .replace(/([a-z0-9])([A-Z])/g, '$1_$2')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '');
  return s || fallback;
}

function parseEditorPath(rawPath: string) {
  const clean = rawPath
    .replace(/\\/g, '/')
    .replace(/^\/+/, '')
    .replace(/^(RU|ENG)\//i, '')
    .replace(/\.json$/i, '');
  const parts = clean.split('/').filter(Boolean);
  if (parts.length < 3) return null;
  const book = normalizeBookSlug(parts[0]);
  const category = parts[1].trim().toLowerCase();
  const slug = toSlug(parts[parts.length - 1]);
  return {
    book,
    category,
    slug,
    normalized: `RU/${book}/${category}/${slug}`,
  };
}

function jsonResp(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
}

export const GET: APIRoute = ({ url }) => {
  if (url.searchParams.get('meta') === '1') {
    const books = Array.from(
      new Set(getDbHomeRows().items.map((i) => i.book).filter(Boolean))
    ).sort();
    return jsonResp({ books, subDirsByCategory: {} });
  }

  const rawPath = url.searchParams.get('path') || '';
  const parsed = parseEditorPath(rawPath);
  if (!parsed) {
    return jsonResp({ error: 'Ожидается путь вида RU/<book>/<category>/<slug>' }, 400);
  }

  const engDocItem = getDbSearchIndex().find(
    (d) =>
      d.l === 'ENG' &&
      d.b.toLowerCase() === parsed.book.toLowerCase() &&
      d.c.toLowerCase() === parsed.category &&
      d.u.toLowerCase().endsWith(`/${parsed.slug}`)
  );

  let row: Record<string, any> | undefined;
  if (fs.existsSync(TRANSLATIONS_DB)) {
    const db = new Database(TRANSLATIONS_DB, { readonly: true });
    try {
      const rows = db
        .prepare(
          `SELECT source_key, source_book, entity_type, alias, name_en, name_ru, body_ru, translator
           FROM translations`
        )
        .all() as Array<Record<string, any>>;

      row = rows.find(
        (r) =>
          normalizeBookSlug(r.source_book) === parsed.book &&
          toSlug(r.alias || r.name_en || r.source_key) === parsed.slug
      );
    } finally {
      db.close();
    }
  }

  const engTitle = row?.name_en || engDocItem?.t || parsed.slug;
  const ruDoc = {
    name: row?.name_ru || '',
    body: row?.body_ru || '',
    translator: row?.translator || '',
    engName: engTitle,
    source: row?.source_book || parsed.book,
    type: row?.entity_type || parsed.category,
    alias: row?.alias || parsed.slug,
  };
  const engDoc = {
    name: engTitle,
    body: engDocItem?.s || '',
    translator: '',
    engName: engTitle,
    source: parsed.book,
    type: parsed.category,
    alias: parsed.slug,
  };

  return jsonResp({ path: parsed.normalized, ru: ruDoc, eng: engDoc });
};

export const POST: APIRoute = async ({ request }) => {
  const body = await request.json();
  const parsed = parseEditorPath(String(body?.path || ''));
  const data = body?.data;
  if (!parsed || !data || typeof data !== 'object') {
    return jsonResp({ error: 'Некорректные данные сохранения' }, 400);
  }

  const db = new Database(TRANSLATIONS_DB);
  try {
    const now = new Date().toISOString().replace(/\.\d+Z$/, 'Z');
    const sourceKey = `pf://${parsed.category}/${parsed.slug}`;
    const nameRu = String(data.name ?? '').trim();
    const nameEn = String(data.engName ?? parsed.slug).trim();
    const bodyRu = String(data.body ?? '').trim();
    const translator = String(data.translator ?? '').trim();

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
      parsed.book,
      parsed.category,
      String(data.alias || parsed.slug),
      nameEn,
      nameRu,
      bodyRu,
      translator,
      now
    );
  } finally {
    db.close();
  }

  return jsonResp({ ok: true, path: parsed.normalized });
};

export const PUT: APIRoute = async ({ request }) => {
  const body = await request.json();
  const book = normalizeBookSlug(String(body?.book || 'other'));
  const category = toSlug(String(body?.category || 'feat'), 'feat');
  const slug = toSlug(
    String(body?.slug || body?.engName || body?.name || 'entry')
  );
  const nameRu = String(body?.name || '').trim();
  const nameEn = String(body?.engName || slug).trim();
  const translator = String(body?.translator || '').trim();

  if (!nameRu) {
    return jsonResp({ error: 'Не указано русское название' }, 400);
  }

  const db = new Database(TRANSLATIONS_DB);
  try {
    const now = new Date().toISOString().replace(/\.\d+Z$/, 'Z');
    const sourceKey = `custom://${category}/${slug}`;
    db.prepare(
      `INSERT INTO translations
         (source_key, source_book, entity_type, alias, name_en, name_ru, body_ru, translator, status, updated_at)
       VALUES (?, ?, ?, ?, ?, ?, '', ?, 'verified', ?)
       ON CONFLICT(source_key) DO UPDATE SET
         source_book = excluded.source_book,
         name_en = excluded.name_en,
         name_ru = excluded.name_ru,
         translator = excluded.translator,
         status = 'verified',
         updated_at = excluded.updated_at`
    ).run(sourceKey, book, category, slug, nameEn, nameRu, translator, now);
  } finally {
    db.close();
  }

  return jsonResp({ ok: true, path: `RU/${book}/${category}/${slug}` });
};
