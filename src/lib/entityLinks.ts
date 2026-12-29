import { getReadonlyDb as __getCachedRoDb, getBooksMap as __getCachedBooksMap } from './srdBuildCache.ts';
import fs from 'node:fs';
import path from 'node:path';
import Database from 'better-sqlite3';

export interface EntityTarget {
  type: string;
  book: string;
  slug: string;
  name: string;
}

interface LinkIndex {
  byTypeSlug: Map<string, EntityTarget>;
  byTypeName: Map<string, EntityTarget>;
}

let cachedIndex: LinkIndex | null = null;

function normSlug(raw: string): string {
  return String(raw || '')
    .trim()
    .replace(/^\/+|\/+$/g, '')
    .replace(/([a-z0-9])([A-Z])/g, '$1_$2')
    .replace(/[-\s]+/g, '_')
    .toLowerCase();
}

function normName(raw: string): string {
  return String(raw || '')
    .replace(/<[^>]+>/g, '')
    .replace(/\s*\([^)]*\)\s*$/, '')
    .replace(/\u0451/gi, '\u0435')
    .replace(/\s+/g, ' ')
    .trim()
    .toLowerCase();
}

export function getEntityLinkIndex(): LinkIndex {
  if (cachedIndex && process.env.NODE_ENV !== 'development') return cachedIndex;

  const byTypeSlug = new Map<string, EntityTarget>();
  const byTypeName = new Map<string, EntityTarget>();
  const dbPath = path.join(process.cwd(), 'data', 'translations.db');

  if (fs.existsSync(dbPath)) {
    const db = __getCachedRoDb();
    try {
      const rows = db
        .prepare(
          `SELECT LOWER(TRIM(COALESCE(type, ''))) AS type,
                  LOWER(TRIM(COALESCE(source, 'core_rulebook'))) AS book,
                  TRIM(COALESCE(url, '')) AS url,
                  TRIM(COALESCE(name, '')) AS name
           FROM ru_sections
           WHERE TRIM(COALESCE(type, '')) <> ''
             AND TRIM(COALESCE(url, '')) <> ''
             AND LOWER(TRIM(COALESCE(type, ''))) <> 'section'
           ORDER BY section_id ASC`
        )
        .all() as EntityTarget[];

      for (const row of rows) {
        const type = row.type;
        const book = row.book || 'core_rulebook';
        const slug = row.url.replace(/^\/+|\/+$/g, '');
        if (!type || !slug) continue;

        const target: EntityTarget = { type, book, slug, name: row.name };
        const slugKey = `${type}:${normSlug(slug)}`;
        if (!byTypeSlug.has(slugKey)) byTypeSlug.set(slugKey, target);

        const cleanName = normName(row.name);
        if (cleanName) {
          const nameKey = `${type}:${cleanName}`;
          if (!byTypeName.has(nameKey)) byTypeName.set(nameKey, target);
        }
      }
    } finally {
      // shared cached readonly DB via srdBuildCache.ts
    }
  }

  cachedIndex = { byTypeSlug, byTypeName };
  return cachedIndex;
}

export function withBaseUrl(relPath: string): string {
  const base = String(import.meta.env.BASE_URL || '/').replace(/\/+$/, '');
  const clean = `/${String(relPath || '').replace(/^\/+/, '')}`;
  return base && base !== '/' ? `${base}${clean}` : clean;
}

export function resolveEntityHref(
  lang: string,
  type: string,
  slugOrName: string,
  fallbackBook = 'core_rulebook'
): string | null {
  const langKey = String(lang || 'RU').toUpperCase() === 'ENG' ? 'ENG' : 'RU';
  const t = String(type || '').trim().toLowerCase();
  if (!t || !slugOrName) return null;

  const idx = getEntityLinkIndex();
  const hit =
    idx.byTypeSlug.get(`${t}:${normSlug(slugOrName)}`) ||
    idx.byTypeName.get(`${t}:${normName(slugOrName)}`);

  if (!hit) {
    const fallbackSlug = normSlug(slugOrName);
    return fallbackSlug ? withBaseUrl(`/${langKey}/${fallbackBook}/${t}/${fallbackSlug}`) : null;
  }
  return withBaseUrl(`/${langKey}/${hit.book}/${hit.type}/${hit.slug}`);
}

export function rewriteLegacyEntityLinks(html: string, lang = 'RU'): string {
  if (!html || !/<a\b/i.test(html)) return html;
  return html.replace(
    /<a\b([^>]*?)\bhref\s*=\s*["']([^"']+)["']([^>]*)>([\s\S]*?)<\/a>/gi,
    (full, pre, rawHref, post, inner) => {
      const href = String(rawHref || '').trim();
      if (!href || href.startsWith('#') || /^https?:/i.test(href)) return full;
      const m = href.match(/^\/([a-z_]+)\/([a-zA-Z0-9_-]+)\/?$/);
      if (!m) return full;
      const resolved = resolveEntityHref(lang, m[1], m[2]);
      return resolved ? `<a${pre}href="${resolved}"${post}>${inner}</a>` : inner;
    }
  );
}
