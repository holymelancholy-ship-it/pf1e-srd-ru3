import fs from 'node:fs';
import path from 'node:path';
import Database from 'better-sqlite3';

let dbInstance: Database.Database | null = null;
let booksCache: Record<string, any> | null = null;
let lookupMapsCache: {
  races: Map<string, string>;
  classes: Map<string, string>;
  skills: Map<string, { href: string; attr: string }>;
} | null = null;

export function getReadonlyDb(): Database.Database | null {
  if (dbInstance && dbInstance.open) return dbInstance;
  const dbPath = path.join(process.cwd(), 'data', 'translations.db');
  if (!fs.existsSync(dbPath)) return null;
  const inst = new Database(dbPath, { readonly: true, fileMustExist: true });
  inst.pragma('mmap_size = 268435456');
  inst.pragma('cache_size = -64000');
  inst.close = (() => inst) as typeof inst.close;
  dbInstance = inst;
  return dbInstance;
}

export function getBooksMap(): Record<string, any> {
  if (booksCache) return booksCache;
  const bPath = path.join(process.cwd(), 'data', 'books.json');
  booksCache = fs.existsSync(bPath)
    ? (JSON.parse(fs.readFileSync(bPath, 'utf-8')).books || {})
    : {};
  return booksCache;
}

export function getLookupMaps() {
  if (lookupMapsCache) return lookupMapsCache;
  const races = new Map<string, string>();
  const classes = new Map<string, string>();
  const skills = new Map<string, { href: string; attr: string }>();
  const db = getReadonlyDb();
  if (db) {
    const rows = db
      .prepare(
        `SELECT LOWER(TRIM(type)) AS type, COALESCE(source, '') AS source,
                COALESCE(url, '') AS url, COALESCE(name, '') AS name
         FROM ru_sections
         WHERE LOWER(TRIM(type)) IN ('race', 'class', 'skill')
           AND COALESCE(TRIM(url), '') <> ''
           AND COALESCE(TRIM(name), '') <> ''`
      )
      .all() as Array<{ type: string; source: string; url: string; name: string }>;
    for (const r of rows) {
      const k = r.name.trim().toLowerCase();
      const b = r.source.trim().toLowerCase() || 'core_rulebook';
      const u = r.url.trim().replace(/^\/+|\/+$/g, '');
      if (r.type === 'race' && !races.has(k)) races.set(k, `/RU/${b}/race/${u}`);
      if (r.type === 'class' && !classes.has(k)) classes.set(k, `/RU/${b}/class/${u}`);
      if (r.type === 'skill' && !skills.has(k)) skills.set(k, { href: `/RU/${b}/skill/${u}`, attr: '' });
    }
  }
  lookupMapsCache = { races, classes, skills };
  return lookupMapsCache;
}
