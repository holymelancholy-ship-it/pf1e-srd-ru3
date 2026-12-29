const __cachedRoDbs = new Map<string, any>();
function __openCachedRoDb(Ctor: any, dbFile: string, opts?: any) {
  if (opts && opts.readonly === false) return new Ctor(dbFile, opts);
  const key = String(dbFile);
  const hit = __cachedRoDbs.get(key);
  if (hit && hit.open !== false) return hit;
  const inst = opts ? new Ctor(dbFile, opts) : new Ctor(dbFile, { readonly: true });
  try {
    inst.pragma('mmap_size = 268435456');
    inst.pragma('cache_size = -64000');
  } catch {}
  const origClose = typeof inst.close === 'function' ? inst.close.bind(inst) : null;
  inst.close = () => {
    if (process.env.NODE_ENV === 'development' && origClose) {
      __cachedRoDbs.delete(key);
      return origClose();
    }
  };
  __cachedRoDbs.set(key, inst);
  return inst;
}

import Database from "better-sqlite3";
import fs from "node:fs";
import path from "node:path";

const DATA_DIR =
  process.env.PF_DATA_DIR ?? path.resolve(process.cwd(), "data");

const ENTITY_TO_SECTION: Record<string, string> = {
  class: "class",
  prestige: "prestige",
  npc: "npc",
  feat: "feat",
  race: "race",
  racial_trait: "racial_trait",
  skill: "skill",
  spell: "spell",
  mythic_spell: "mythic_spell",
  creature: "creature",
  affliction: "affliction",
  animal_companion: "animal_companion",
  trait: "trait",
  class_archetype: "class_archetype",
  trap: "trap",
  haunt: "haunt",
  item: "item",
  settlement: "settlement",
  vehicle: "vehicle",
  drawback: "drawback",
  ability: "ability",
  resource: "resource",
  kingdom_resource: "kingdom_resource",
  army: "army",
};

const ALLOWED_PSRD_TYPES = new Set(Object.keys(ENTITY_TO_SECTION));

export interface DbSummaryItem {
  lang: "RU" | "ENG";
  book: string;
  section: string;
}

export interface SearchIndexDoc {
  l: "RU" | "ENG";
  c: string;
  b: string;
  t: string;
  e: string;
  s: string;
  u: string;
}

export interface DbPageEntry {
  lang: "RU" | "ENG";
  book: string;
  category: string;
  slug: string;
  title: string;
  engName: string;
  body: string;
  translator?: string;
}

interface EngBookRow {
  book: string;
  section: string;
  name: string;
  description: string;
  body: string;
  slug: string;
}

function normalizeSection(
  rawType: string | null | undefined,
  rawSubtype?: string | null,
  rawHint?: string | null
): string | null {
  const rawKey = String(rawType || "").trim().toLowerCase();
  if (rawKey === "god" || rawKey === "domain" || rawKey === "order") return rawKey;

  if (!rawType) return null;
  const sub = (rawSubtype || "").trim().toLowerCase();
  const hint = (rawHint || "").trim().toLowerCase();
  if (sub === "prestige" || sub === "prestige_class") return "prestige";
  if (sub === "npc") return "npc";
  const key = rawType.trim().toLowerCase();
  if (key === "item") {
    const combined = `${sub} ${hint}`;
    if (combined.includes("artifact")) return "artifact";
    if (
      sub.includes("magic") ||
      hint.includes("__magic__") ||
      /\b(wondrous|ring|rod|staff|wand|scroll|potion|cursed)\b/.test(combined)
    ) {
      return "magic_item";
    }
    if (sub.includes("goods") || /\b(goods|service)\b/.test(hint)) {
      return "goods_services";
    }
    if (sub === "weapon" || sub === "alchemical" || combined.includes("weapon")) {
      return "weapon";
    }
    if (
      sub === "armor" ||
      sub === "shield" ||
      combined.includes("armor") ||
      combined.includes("shield")
    ) {
      return "armor";
    }
    return hint ? "goods_services" : "mundane_item";
  }
  return ENTITY_TO_SECTION[key] ?? key;
}

function toSlug(raw: string, fallback = "entry"): string {
  const s = (raw || "")
    .trim()
    .replace(/([a-z0-9])([A-Z])/g, "$1_$2")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  return s || fallback;
}

function stripTags(raw: string | null | undefined, maxLen = 180): string {
  if (!raw) return "";
  const clean = raw
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  return clean.length > maxLen ? `${clean.slice(0, maxLen).trim()}…` : clean;
}

let cachedBookMap: Map<string, string> | null = null;
let cachedEngRows: EngBookRow[] | null = null;
let cachedEngSectionLookup: Map<string, string> | null = null;

function getBookSlugMap(): Map<string, string> {
  if (cachedBookMap) return cachedBookMap;
  const map = new Map<string, string>();
  const booksPath = path.join(DATA_DIR, "books.json");
  if (fs.existsSync(booksPath)) {
    const parsed = JSON.parse(fs.readFileSync(booksPath, "utf-8"));
    for (const [slug, info] of Object.entries<any>(parsed.books ?? {})) {
      const norm = toSlug(slug);
      map.set(slug.toLowerCase(), norm);
      map.set(norm, norm);
      for (const key of ["abbr", "engTitle", "ruTitle", "psrd_db", "db", "file"]) {
        if (info?.[key]) {
          const val = String(info[key]).replace(/\.db$/i, "").trim().toLowerCase();
          map.set(val, norm);
          map.set(toSlug(val), norm);
        }
      }
      for (const alias of info?.aliases ?? []) {
        const val = String(alias).replace(/\.db$/i, "").trim().toLowerCase();
        map.set(val, norm);
        map.set(toSlug(val), norm);
      }
    }
  }
  cachedBookMap = map;
  return map;
}

export function normalizeBookSlug(rawBook: string | null | undefined): string {
  const cleaned = (rawBook || "other").replace(/\.db$/i, "").trim().toLowerCase();
  const map = getBookSlugMap();
  return map.get(cleaned) ?? map.get(toSlug(cleaned)) ?? toSlug(cleaned, "other");
}

function formatEngHtml(description: string, body: string): string {
  const parts: string[] = [];
  if (description.trim()) {
    parts.push(`<p><em>${description.trim()}</em></p>`);
  }
  if (body.trim()) {
    parts.push(body.trim());
  }
  return parts.join("\n");
}
function readEngBookRows(): EngBookRow[] {
  if (cachedEngRows) return cachedEngRows;
  const psrdDir = path.join(DATA_DIR, "psrd");
  if (!fs.existsSync(psrdDir)) {
    cachedEngRows = [];
    return cachedEngRows;
  }

  const files = fs
    .readdirSync(psrdDir)
    .filter((f) => /^book-.*\.db$/i.test(f))
    .sort();

  const out: EngBookRow[] = [];

  for (const file of files) {
    const fallbackBook = normalizeBookSlug(file);
    const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
    try {
      const hasSections = db
        .prepare(
          `SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sections'`
        )
        .get();
      if (!hasSections) continue;

      const rows = db
        .prepare(
          `SELECT s.type, s.subtype, s.name, s.source, s.description, s.body,
                  CASE
                    WHEN LOWER(TRIM(s.type)) = 'item' AND EXISTS (
                      SELECT 1 FROM sqlite_master m
                      WHERE m.type = 'table' AND m.name = 'item_details'
                    )
                    THEN COALESCE(s.url, '') || ' ' || CASE
                      WHEN EXISTS (
                        SELECT 1 FROM item_details d
                        WHERE d.section_id = s.section_id
                          AND (COALESCE(TRIM(d.aura), '') <> '' OR COALESCE(TRIM(d.cl), '') <> '')
                      ) THEN '__magic__' ELSE ''
                    END
                    ELSE s.url
                  END AS url
           FROM sections s
           WHERE COALESCE(TRIM(s.name), '') <> ''`
        )
        .all() as Array<{
        type: string | null;
        subtype: string | null;
        name: string;
        source: string | null;
        description: string | null;
        body: string | null;
          url?: string | null;
      }>;

      for (const row of rows) {
        const rawType = (row.type || "").trim().toLowerCase();
        const rawSub = (row.subtype || "").trim().toLowerCase();
        if (!ALLOWED_PSRD_TYPES.has(rawType) && !ALLOWED_PSRD_TYPES.has(rawSub)) {
          continue;
        }
        const section = normalizeSection(row.type, row.subtype, row.url);
        if (!section) continue;
        const book =
          row.source && row.source.trim()
            ? normalizeBookSlug(row.source)
            : fallbackBook;
        out.push({
          book,
          section,
          name: row.name.trim(),
          description: row.description ?? "",
          body: row.body ?? "",
          slug: toSlug(row.name),
        });
      }
    } finally {
      db.close();
    }
  }

  cachedEngRows = out;
  return out;
}

function getEngSectionLookup(): Map<string, string> {
  if (cachedEngSectionLookup) return cachedEngSectionLookup;
  const map = new Map<string, string>();
  for (const row of readEngBookRows()) {
    if (
      row.section === "class" ||
      row.section === "prestige" ||
      row.section === "npc"
    ) {
      map.set(`${row.book}::${row.slug}`, row.section);
      if (!map.has(`slug::${row.slug}`)) {
        map.set(`slug::${row.slug}`, row.section);
      }
    }
  }
  cachedEngSectionLookup = map;
  return map;
}

function resolveRuSection(
  entityType: string | null | undefined,
  sourceBook: string | null | undefined,
  aliasOrName: string | null | undefined
): string | null {
  const base = normalizeSection(entityType);
  if (base !== "class") return base;

  const lookup = getEngSectionLookup();
  const book = normalizeBookSlug(sourceBook);
  const slug = toSlug(aliasOrName || "");
  if (!slug) return base;

  return lookup.get(`${book}::${slug}`) ?? lookup.get(`slug::${slug}`) ?? base;
}

function loadRuChildMap(db: Database.Database): Map<number, string> {
  const map = new Map<number, string>();
  const children = db
    .prepare(
      `SELECT parent_id, name, body
       FROM ru_sections
       WHERE parent_id IS NOT NULL
         AND COALESCE(subtype, '') <> 'advancement'
       ORDER BY parent_id ASC, lft ASC, section_id ASC`
    )
    .all() as Array<{
    parent_id: number;
    name: string | null;
    body: string | null;
  }>;

  const grouped = new Map<number, string[]>();
  for (const ch of children) {
    const parts = grouped.get(ch.parent_id) ?? [];
    const title = (ch.name || "").trim();
    const body = (ch.body || "").trim();
    if (title) parts.push(`\x3ch3\x3e${title}\x3c/h3\x3e`);
    if (body) parts.push(body);
    grouped.set(ch.parent_id, parts);
  }

  for (const [parentId, parts] of grouped.entries()) {
    map.set(parentId, parts.join("\n"));
  }
  return map;
}

export function getDbHomeRows(): {
  hasRu: boolean;
  hasEng: boolean;
  items: DbSummaryItem[];
} {
  const items: DbSummaryItem[] = [];
  let hasRu = false;
  let hasEng = false;

  const translationsPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(translationsPath)) {
    const db = __openCachedRoDb(Database, translationsPath, { readonly: true });
    try {
      const hasRuSections = db
        .prepare(
          `SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'ru_sections'`
        )
        .get();

      if (hasRuSections) {
        const secRows = db
          .prepare(
            `SELECT type, subtype, source
             FROM ru_sections
             WHERE (parent_id IS NULL OR (LOWER(TRIM(COALESCE(type, ''))) = 'domain' AND LOWER(TRIM(COALESCE(subtype, ''))) = 'subdomain'))
               AND COALESCE(TRIM(name), '') <> ''`
          )
          .all() as Array<{
          type: string | null;
          subtype: string | null;
          source: string | null;
        }>;

        hasRu = secRows.length > 0;
        for (const row of secRows) {
          const section = normalizeSection(row.type, row.subtype);
          if (section) {
            items.push({
              lang: "RU",
              book: normalizeBookSlug(row.source),
              section,
            });
          }
        }
      }
    } finally {
      db.close();
    }
  }

  const engRows = readEngBookRows();
  if (engRows.length > 0) {
    hasEng = true;
    for (const row of engRows) {
      items.push({ lang: "ENG", book: row.book, section: row.section });
    }
  }

    const existingAbilities = new Set(
    items
      .filter((it) => it.section === "ability")
      .map((it) => `${it.lang}/${it.book}/${it.slug}`)
  );
  for (const ab of getDbAbilities()) {
    const ak = `${ab.lang}/${ab.book}/${ab.slug}`;
    if (existingAbilities.has(ak)) continue;
    existingAbilities.add(ak);
    items.push({
      lang: ab.lang,
      book: ab.book,
      section: "ability",
      slug: ab.slug,
      title: ab.title,
    });
  }

  const existingRules = new Set(
    items
      .filter((it) => it.section === "rules")
      .map((it) => `${it.lang}/${it.book}/${it.slug}`)
  );
  for (const rule of getDbRules()) {
    if (rule.lang !== "ENG") continue;
    const rk = `${rule.lang}/${rule.book}/${rule.slug}`;
    if (existingRules.has(rk)) continue;
    existingRules.add(rk);
    items.push({
      lang: rule.lang,
      book: rule.book,
      section: "rules",
      slug: rule.slug,
      title: rule.title,
    });
  }


  const filteredItems = items.filter(
    (it) => !(it.lang === "ENG" && it.section === "ability")
  );
  items.length = 0;
  items.push(...filteredItems);

  const seenAb = new Set<string>();
  for (const ab of getDbAbilities()) {
    continue;
    const ak = `${ab.book}/${ab.slug}`;
    if (seenAb.has(ak)) continue;
    seenAb.add(ak);
    items.push({
      lang: "ENG",
      book: ab.book,
      section: "ability",
      slug: ab.slug,
      title: ab.title,
    });
  }

  for (const cat of ["domain", "order"] as const) {
    const seenCat = new Set<string>();
    for (const ru of getDbEntriesByCategory(cat)) {
      if (ru.lang !== "RU") continue;
      const peer = getEngDomainOrOrderPeer(cat, ru.slug);
      if (!peer) continue;
      const ck = `${ru.book}/${ru.slug}`;
      if (seenCat.has(ck)) continue;
      seenCat.add(ck);
      items.push({
        lang: "ENG",
        book: ru.book,
        section: cat,
        slug: ru.slug,
        title: peer.title,
      });
    }
  }

return { hasRu, hasEng, items };
}


function __appendUmrSearchItems(list: any[]): any[] {
  try {
    const ctPath = path.join(process.cwd(), 'data', 'cache', 'pf_api', 'creatureTypes.json');
    if (fs.existsSync(ctPath)) {
      const ctRaw = JSON.parse(fs.readFileSync(ctPath, 'utf-8'));
      if (Array.isArray(ctRaw)) {
        for (const it of ctRaw) {
          const ruName = String(it?.name || '').trim();
          const engName = String(it?.engName || '').trim();
          const al = String(it?.alias || '').trim().replace(/[^a-zA-Z0-9_-]+/g, '_');
          if (!ruName || !al) continue;
          list.push({
            t: engName ? `${ruName} (${engName})` : ruName,
            e: engName,
            l: 'RU',
            b: 'bestiary',
            c: 'rules',
            u: `/RU/bestiary/rules/bestiary_appendix_creature_types#ct-${al}`,
          });
        }
      }
    }
    const umrPath = path.join(process.cwd(), 'data', 'cache', 'pf_api', 'monsterAbilities.json');
    if (!fs.existsSync(umrPath)) return list;
    const raw = JSON.parse(fs.readFileSync(umrPath, 'utf-8'));
    if (!Array.isArray(raw)) return list;
    const bookMap: Record<string, string> = {
      bestiary1: 'bestiary',
      bestiary2: 'bestiary_2',
      bestiary3: 'bestiary_3',
      bestiary4: 'bestiary_4',
      bestiary5: 'bestiary_5',
      bestiary6: 'bestiary_6',
    };
    for (const it of raw) {
      const ruName = String(it?.name || '').trim();
      const engName = String(it?.engName || '').trim();
      const al = String(it?.alias || '').trim().replace(/[^a-zA-Z0-9_-]+/g, '_');
      if (!ruName || !al) continue;
      const bAlias = String(it?.book?.alias || 'bestiary1').toLowerCase();
      const bSlug = bookMap[bAlias] || 'bestiary';
      const url = `/RU/bestiary/rules/bestiary_appendix_universal_monster_rules#umr-${al}`;
      list.push({
        t: engName ? `${ruName} (${engName})` : ruName,
        e: engName,
        l: 'RU',
        b: bSlug,
        c: 'rules',
        u: url,
      });
    }
  } catch {}
  return list;
}

export function getDbSearchIndex(): SearchIndexDoc[] {
  const docs: SearchIndexDoc[] = [];

  const translationsPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(translationsPath)) {
    const db = __openCachedRoDb(Database, translationsPath, { readonly: true });
    try {
      const hasRuSections = db
        .prepare(
          `SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'ru_sections'`
        )
        .get();

      if (hasRuSections) {
        const childMap = loadRuChildMap(db);
        const secRows = db
          .prepare(
            `SELECT section_id, type, subtype, name, source, description, body, url, source_key
             FROM ru_sections
             WHERE (parent_id IS NULL OR (LOWER(TRIM(COALESCE(type, ''))) = 'domain' AND LOWER(TRIM(COALESCE(subtype, ''))) = 'subdomain'))
               AND COALESCE(TRIM(name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        for (const row of secRows) {
          const c = normalizeSection(row.type, row.subtype);
          if (!c) continue;
          const b = normalizeBookSlug(row.source);
          const slug = toSlug(row.url || row.name || row.source_key || "entry");
          const t = String(row.name || slug).trim();
          const fullBody = [row.description, row.body, childMap.get(Number(row.section_id))]
            .filter(Boolean)
            .join(" ");
          docs.push({
            l: "RU",
            c,
            b,
            t,
            e: "",
            s: stripTags(fullBody),
            u: `/RU/${b}/${c}/${slug}`,
          });
        }
      }
    } finally {
      db.close();
    }
  }

  for (const row of readEngBookRows()) {
    docs.push({
      l: "ENG",
      c: row.section,
      b: row.book,
      t: row.name,
      e: "",
      s: stripTags(row.description || row.body),
      u: `/ENG/${row.book}/${row.section}/${row.slug}`,
    });
  }

  return __appendUmrSearchItems(docs);
}

export function getDbEntriesByCategory(category: string): DbPageEntry[] {
  const target = normalizeSection(category);
  if (!target) return [];

  const result: DbPageEntry[] = [];
  const translationsPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(translationsPath)) {
    const db = __openCachedRoDb(Database, translationsPath, { readonly: true });
    try {
      const hasRuSections = db
        .prepare(
          `SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'ru_sections'`
        )
        .get();

      if (hasRuSections) {
        const childMap = loadRuChildMap(db);
        const rows = db
          .prepare(
            `SELECT section_id, type, subtype, name, source, description, body, url, source_key, translator
             FROM ru_sections
             WHERE (parent_id IS NULL OR (LOWER(TRIM(COALESCE(type, ''))) = 'domain' AND LOWER(TRIM(COALESCE(subtype, ''))) = 'subdomain'))
               AND COALESCE(TRIM(name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        for (const row of rows) {
          const cat = normalizeSection(row.type, row.subtype);
          if (cat !== target) continue;
          const book = normalizeBookSlug(row.source);
          const slug = toSlug(row.url || row.name || row.source_key || "entry");
          const title = String(row.name || slug).trim();
          const childHtml = childMap.get(Number(row.section_id)) || "";
          const body = [formatEngHtml(String(row.description ?? ""), String(row.body ?? "")), childHtml]
            .filter(Boolean)
            .join("\n");

          result.push({
            lang: "RU",
            book,
            category: target,
            slug,
            title,
            engName: "",
            body,
            translator: String(row.translator || "").trim(),
          });
        }
      }
    } finally {
      db.close();
    }
  }

  for (const row of readEngBookRows()) {
    if (row.section !== target) continue;
    result.push({
      lang: "ENG",
      book: row.book,
      category: target,
      slug: row.slug,
      title: row.name,
      engName: row.name,
      body: formatEngHtml(row.description, row.body),
      translator: "",
    });
  }

  return result;
}

export interface DbAfflictionEntry {
  lang: "RU" | "ENG";
  book: string;
  slug: string;
  title: string;
  engName: string;
  subtype: string;
  contracted: string;
  save: string;
  onset: string;
  frequency: string;
  effect: string;
  cure: string;
  body: string;
  translator: string;
}

let cachedAfflictions: DbAfflictionEntry[] | null = null;

export function getDbAfflictions(): DbAfflictionEntry[] {
  if (cachedAfflictions) return cachedAfflictions;
  const out: DbAfflictionEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const hasTables = db
          .prepare(
            `SELECT COUNT(*) AS cnt FROM sqlite_master
             WHERE type = 'table' AND name IN ('sections', 'affliction_details')`
          )
          .get() as { cnt: number };
        if (hasTables.cnt < 2) continue;

        const rows = db
          .prepare(
            `SELECT
               s.subtype, s.name, s.source, s.description, s.body,
               d.contracted, d.save, d.onset, d.frequency,
               d.effect, d.initial_effect, d.secondary_effect, d.cure
             FROM sections s
             LEFT JOIN affliction_details d ON d.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'affliction'
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, string | null>>;

        for (const r of rows) {
          const book =
            r.source && r.source.trim()
              ? normalizeBookSlug(r.source)
              : fallbackBook;
          const effectParts = [
            r.effect,
            r.initial_effect ? `Initial: ${r.initial_effect}` : "",
            r.secondary_effect ? `Secondary: ${r.secondary_effect}` : "",
          ]
            .map((v) => (v || "").trim())
            .filter(Boolean);

          out.push({
            lang: "ENG",
            book,
            slug: toSlug(r.name || "affliction"),
            title: (r.name || "").trim(),
            engName: (r.name || "").trim(),
            subtype: (r.subtype || "").trim(),
            contracted: (r.contracted || "").trim(),
            save: (r.save || "").trim(),
            onset: (r.onset || "").trim(),
            frequency: (r.frequency || "").trim(),
            effect: effectParts.join("; "),
            cure: (r.cure || "").trim(),
            body: formatEngHtml(r.description ?? "", r.body ?? ""),
            translator: "",
          });
        }
      } finally {
        db.close();
      }
    }
  }

  const tPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(tPath)) {
    const tdb = __openCachedRoDb(Database, tPath, { readonly: true });
    try {
      const hasTables = tdb
        .prepare(
          `SELECT COUNT(*) AS cnt FROM sqlite_master
           WHERE type = 'table' AND name IN ('ru_sections', 'ru_affliction_details')`
        )
        .get() as { cnt: number };

      if (hasTables.cnt === 2) {
        const rows = tdb
          .prepare(
            `SELECT
               s.subtype, s.name, s.source, s.body, s.url, s.source_key, s.translator,
               d.contracted, d.save, d.onset, d.frequency,
               d.effect, d.initial_effect, d.secondary_effect, d.cure
             FROM ru_sections s
             LEFT JOIN ru_affliction_details d ON d.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'affliction'
               AND (s.parent_id IS NULL OR (LOWER(TRIM(COALESCE(s.type, ''))) = 'domain' AND LOWER(TRIM(COALESCE(s.subtype, ''))) = 'subdomain'))
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        for (const r of rows) {
          const book = normalizeBookSlug(String(r.source || "other"));
          const slug = toSlug(String(r.url || r.name || r.source_key || "affliction"));
          const engPeer =
            out.find((e) => e.lang === "ENG" && e.book === book && e.slug === slug) ??
            out.find((e) => e.lang === "ENG" && e.slug === slug);
          const effectParts = [
            r.effect,
            r.initial_effect ? `\u041d\u0430\u0447\u0430\u043b\u044c\u043d\u044b\u0439: ${r.initial_effect}` : "",
            r.secondary_effect ? `\u0412\u0442\u043e\u0440\u0438\u0447\u043d\u044b\u0439: ${r.secondary_effect}` : "",
          ]
            .map((v) => String(v || "").trim())
            .filter(Boolean);

          out.push({
            lang: "RU",
            book,
            slug,
            title: String(r.name || slug).trim(),
            engName: engPeer?.engName || "",
            subtype: String(r.subtype || engPeer?.subtype || "").trim(),
            contracted: String(r.contracted || "").trim(),
            save: String(r.save || "").trim(),
            onset: String(r.onset || "").trim(),
            frequency: String(r.frequency || "").trim(),
            effect: effectParts.join("; "),
            cure: String(r.cure || "").trim(),
            body: String(r.body || "").trim(),
            translator: String(r.translator || "").trim(),
          });
        }
      }
    } finally {
      tdb.close();
    }
  }

  cachedAfflictions = out;
  return out;
}
export interface AnimalCompanionStats {
  level: string;
  size: string;
  speed: string;
  ac: string;
  attack: string;
  ability_scores: string;
  special_attacks: string;
  special_qualities: string;
  cmd: string;
  bonus_feat: string;
}

export interface DbAnimalCompanionEntry {
  lang: "RU" | "ENG";
  book: string;
  slug: string;
  sourceKey: string;
  title: string;
  engName: string;
  translator: string;
  start: AnimalCompanionStats;
  advancement: AnimalCompanionStats | null;
  body: string;
}
let cachedAnimalCompanions: DbAnimalCompanionEntry[] | null = null;

function mapAcRow(r: Record<string, any>): AnimalCompanionStats {
  const qualities = [r.special_qualities, r.special_abilities]
    .map((v) => String(v ?? "").trim())
    .filter(Boolean)
    .join("; ");

  return {
    level: String(r.level ?? "").trim(),
    size: String(r.size ?? "").trim(),
    speed: String(r.speed ?? "").trim(),
    ac: String(r.ac ?? "").trim(),
    attack: String(r.attack ?? "").trim(),
    ability_scores: String(r.ability_scores ?? "").trim(),
    special_attacks: String(r.special_attacks ?? "").trim(),
    special_qualities: qualities,
    cmd: String(r.cmd ?? "").trim(),
    bonus_feat: String(r.bonus_feat ?? "").trim(),
  };
}


export function getDbAnimalCompanions(): DbAnimalCompanionEntry[] {
  if (cachedAnimalCompanions) return cachedAnimalCompanions;
  const out: DbAnimalCompanionEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const hasTables = db
          .prepare(
            `SELECT COUNT(*) AS cnt FROM sqlite_master
             WHERE type = 'table' AND name IN ('sections', 'animal_companion_details')`
          )
          .get() as { cnt: number };
        if (hasTables.cnt < 2) continue;

        const rows = db
          .prepare(
            `SELECT
               s.section_id, s.parent_id, s.subtype, s.name, s.source, s.url, s.description, s.body,
               d.level, d.size, d.speed, d.ac, d.attack, d.ability_scores,
               d.special_attacks, d.special_qualities, d.special_abilities, d.cmd, d.bonus_feat
             FROM sections s
             LEFT JOIN animal_companion_details d ON d.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'animal_companion'
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        const advByParent = new Map<number, AnimalCompanionStats>();
        for (const r of rows) {
          if (
            String(r.subtype || "").toLowerCase() === "advancement" &&
            r.parent_id != null
          ) {
            advByParent.set(Number(r.parent_id), mapAcRow(r));
          }
        }

        for (const r of rows) {
          if (String(r.subtype || "").toLowerCase() === "advancement") continue;
          const book =
            r.source && String(r.source).trim()
              ? normalizeBookSlug(String(r.source))
              : fallbackBook;
          const name = String(r.name || "").trim();

          out.push({
            lang: "ENG",
            book,
            slug: toSlug(name),
            sourceKey: String(r.url || "").trim(),
            title: name,
            engName: name,
            translator: "",
            start: mapAcRow(r),
            advancement: advByParent.get(Number(r.section_id)) ?? null,
            body: formatEngHtml(String(r.description ?? ""), String(r.body ?? "")),
          });
        }
      } finally {
        db.close();
      }
    }
  }

  const translationsPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(translationsPath)) {
    const db = __openCachedRoDb(Database, translationsPath, { readonly: true });
    try {
      const hasRuAc = db
        .prepare(
          `SELECT COUNT(*) AS cnt FROM sqlite_master
           WHERE type = 'table' AND name IN ('ru_sections', 'ru_animal_companion_details')`
        )
        .get() as { cnt: number };

      if (hasRuAc.cnt === 2) {
        const rows = db
          .prepare(
            `SELECT
               s.section_id, s.parent_id, s.subtype, s.name, s.source,
               s.description, s.body, s.url, s.source_key, s.translator,
               d.level, d.size, d.speed, d.ac, d.attack, d.ability_scores,
               d.special_attacks, d.special_qualities, d.special_abilities, d.cmd, d.bonus_feat
             FROM ru_sections s
             LEFT JOIN ru_animal_companion_details d ON d.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'animal_companion'
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        const ruAdvByParent = new Map<number, AnimalCompanionStats>();
        for (const r of rows) {
          if (
            String(r.subtype || "").toLowerCase() === "advancement" &&
            r.parent_id != null
          ) {
            ruAdvByParent.set(Number(r.parent_id), mapAcRow(r));
          }
        }

        for (const r of rows) {
          if (String(r.subtype || "").toLowerCase() === "advancement") continue;
          const book = normalizeBookSlug(String(r.source || "other"));
          const slug = toSlug(String(r.url || r.name || r.source_key));
          const baseKey = String(r.source_key || "").split("#")[0].trim();
          const engPeer =
            out.find(
              (e) =>
                e.lang === "ENG" &&
                (e.slug === slug || (Boolean(baseKey) && e.sourceKey === baseKey))
            ) ?? null;

          out.push({
            lang: "RU",
            book,
            slug,
            sourceKey: baseKey,
            title: String(r.name || "").trim(),
            engName: engPeer?.engName || "",
            translator: String(r.translator || "").trim(),
            start: mapAcRow(r),
            advancement: ruAdvByParent.get(Number(r.section_id)) ?? null,
            body: formatEngHtml(String(r.description ?? ""), String(r.body ?? "")),
          });
        }
      }
    } finally {
      db.close();
    }
  }

  cachedAnimalCompanions = out;
  return out;
}


export interface DbClassEntry {
  lang: "RU" | "ENG";
  bucket: "class" | "prestige" | "npc";
  book: string;
  slug: string;
  title: string;
  engName: string;
  subtype: string;
  hitDie: string;
  alignment: string;
  description: string;
  body: string;
  translator: string;

}

const cachedClassesByBucket = new Map<string, DbClassEntry[]>();

export function getDbClasses(
  bucket: "class" | "prestige" | "npc" = "class"
): DbClassEntry[] {
  const cached = cachedClassesByBucket.get(bucket);
  if (cached) return cached;

  const out: DbClassEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const hasTables = db
          .prepare(
            `SELECT COUNT(*) AS cnt FROM sqlite_master
             WHERE type = 'table' AND name IN ('sections', 'class_details')`
          )
          .get() as { cnt: number };
        if (hasTables.cnt < 2) continue;

        const rows = db
          .prepare(
            `SELECT
               s.section_id, s.lft, s.rgt, s.type, s.subtype, s.name, s.source,
               s.description, s.body, d.alignment, d.hit_die
             FROM sections s
             LEFT JOIN class_details d ON d.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'class'
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        const childStmt = db.prepare(
          `SELECT name, body
           FROM sections
           WHERE lft > ? AND rgt < ?
             AND COALESCE(TRIM(name), '') <> ''
           ORDER BY lft ASC`
        );

        for (const r of rows) {
          const detected = normalizeSection(r.type, r.subtype);
          if (detected !== bucket) continue;

          const book =
            r.source && String(r.source).trim()
              ? normalizeBookSlug(String(r.source))
              : fallbackBook;
          const name = String(r.name || "").trim();

          const htmlParts: string[] = [];
          if (r.body && String(r.body).trim()) {
            htmlParts.push(String(r.body).trim());
          }
          if (r.lft != null && r.rgt != null) {
            const children = childStmt.all(r.lft, r.rgt) as Array<{
              name: string;
              body: string | null;
            }>;
            for (const ch of children) {
              htmlParts.push(`<h3>${ch.name.trim()}</h3>`);
              if (ch.body && ch.body.trim()) {
                htmlParts.push(ch.body.trim());
              }
            }
          }

          out.push({
            lang: "ENG",
            bucket,
            book,
            slug: toSlug(name),
            title: name,
            engName: name,
            subtype: String(r.subtype || "").trim(),
            hitDie: String(r.hit_die || "").trim(),
            alignment: String(r.alignment || "").trim(),
            description: String(r.description || "").trim(),
            body: htmlParts.join("\n"),
            translator: "",
          });
        }
      } finally {
        db.close();
      }
    }
  }

  for (const ru of getDbEntriesByCategory(bucket)) {
    if (ru.lang !== "RU") continue;
    const engPeer = out.find(
      (e) => e.lang === "ENG" && e.book === ru.book && e.slug === ru.slug
    );
    out.push({
      lang: "RU",
      bucket,
      book: ru.book,
      slug: ru.slug,
      title: ru.title,
      engName: ru.engName || engPeer?.engName || "",
      subtype: engPeer?.subtype || "",
      hitDie: engPeer?.hitDie || "",
      alignment: engPeer?.alignment || "",
      description: "",
      body: ru.body,
      translator: ru.translator || "",
    });
  }

  cachedClassesByBucket.set(bucket, out);
  return out;
}
export interface DbNpcEntry {
  lang: "RU" | "ENG";
  book: string;
  slug: string;
  kind: "class" | "creature";
  title: string;
  engName: string;
  cr: string;
  hitDie: string;
  description: string;
  body: string;
  translator: string;
}

let cachedNpcs: DbNpcEntry[] | null = null;

export function getDbNpcs(): DbNpcEntry[] {
  if (cachedNpcs) return cachedNpcs;

  const out: DbNpcEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const tableNames = new Set(
          (
            db
              .prepare(`SELECT name FROM sqlite_master WHERE type = 'table'`)
              .all() as Array<{ name: string }>
          ).map((t) => t.name)
        );
        if (!tableNames.has("sections")) continue;

        const hasClassDetails = tableNames.has("class_details");
        const hasCreatureDetails = tableNames.has("creature_details");

        const rows = db
          .prepare(
            `SELECT
               s.section_id, s.lft, s.rgt, s.type, s.subtype, s.name, s.source,
               s.description, s.body,
               ${hasClassDetails ? "cd.hit_die" : "'' AS hit_die"},
               ${hasCreatureDetails ? "crd.cr" : "'' AS cr"}
             FROM sections s
             ${hasClassDetails ? "LEFT JOIN class_details cd ON cd.section_id = s.section_id" : ""}
             ${hasCreatureDetails ? "LEFT JOIN creature_details crd ON crd.section_id = s.section_id" : ""}
             WHERE LOWER(TRIM(COALESCE(s.subtype, ''))) = 'npc'
               AND LOWER(TRIM(s.type)) IN ('class', 'creature')
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        const childStmt = db.prepare(
          `SELECT name, body
           FROM sections
           WHERE lft > ? AND rgt < ?
             AND COALESCE(TRIM(name), '') <> ''
           ORDER BY lft ASC`
        );

        for (const r of rows) {
          const kind: "class" | "creature" =
            String(r.type || "").trim().toLowerCase() === "class"
              ? "class"
              : "creature";
          const book =
            r.source && String(r.source).trim()
              ? normalizeBookSlug(String(r.source))
              : fallbackBook;
          const name = String(r.name || "").trim();

          const htmlParts: string[] = [];
          if (r.body && String(r.body).trim()) {
            htmlParts.push(String(r.body).trim());
          }
          if (r.lft != null && r.rgt != null) {
            const children = childStmt.all(r.lft, r.rgt) as Array<{
              name: string;
              body: string | null;
            }>;
            for (const ch of children) {
              htmlParts.push(`<h3>${ch.name.trim()}</h3>`);
              if (ch.body && ch.body.trim()) {
                htmlParts.push(ch.body.trim());
              }
            }
          }

          out.push({
            lang: "ENG",
            book,
            slug: toSlug(name),
            kind,
            title: name,
            engName: name,
            cr: String(r.cr ?? "").trim(),
            hitDie: String(r.hit_die ?? "").trim(),
            description: String(r.description ?? "").trim(),
            body: htmlParts.join("\n"),
            translator: "",
          });
        }
      } finally {
        db.close();
      }
    }
  }

  for (const ru of getDbEntriesByCategory("npc")) {
    if (ru.lang !== "RU") continue;
    const engPeer = out.find(
      (e) => e.lang === "ENG" && e.book === ru.book && e.slug === ru.slug
    );
    out.push({
      lang: "RU",
      book: ru.book,
      slug: ru.slug,
      kind: engPeer?.kind ?? "creature",
      title: ru.title,
      engName: ru.engName || engPeer?.engName || "",
      cr: engPeer?.cr || "",
      hitDie: engPeer?.hitDie || "",
      description: "",
      body: ru.body,
      translator: ru.translator || "",
    });
  }

  cachedNpcs = out;
  return out;
}
export interface DbClassArchetypeEntry {
  lang: "RU" | "ENG";
  book: string;
  slug: string;
  title: string;
  engName: string;
  parentClass: string;
  source: string;
  body: string;
  translator: string;
}

let cachedClassArchetypes: DbClassArchetypeEntry[] | null = null;

export function getDbClassArchetypes(): DbClassArchetypeEntry[] {
  if (cachedClassArchetypes) return cachedClassArchetypes;

  const out: DbClassArchetypeEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const hasSections = db
          .prepare(
            `SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sections'`
          )
          .get();
        if (!hasSections) continue;

        const rows = db
          .prepare(
            `SELECT
               s.section_id, s.lft, s.rgt, s.subtype, s.name, s.source,
               s.description, s.body, p.name AS parent_name
             FROM sections s
             LEFT JOIN sections p ON p.section_id = s.parent_id
             WHERE LOWER(TRIM(s.type)) = 'class_archetype'
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        const childStmt = db.prepare(
          `SELECT name, body
           FROM sections
           WHERE lft > ? AND rgt < ?
             AND COALESCE(TRIM(name), '') <> ''
           ORDER BY lft ASC`
        );

        for (const r of rows) {
          const book =
            r.source && String(r.source).trim()
              ? normalizeBookSlug(String(r.source))
              : fallbackBook;
          const name = String(r.name || "").trim();
          const rawParent = String(r.parent_name || r.subtype || "").trim();
          const parentClass = rawParent ? toSlug(rawParent) : "";

          const htmlParts: string[] = [];
          if (r.description && String(r.description).trim()) {
            htmlParts.push(`<p><em>${String(r.description).trim()}</em></p>`);
          }
          if (r.body && String(r.body).trim()) {
            htmlParts.push(String(r.body).trim());
          }
          if (r.lft != null && r.rgt != null) {
            const children = childStmt.all(r.lft, r.rgt) as Array<{
              name: string;
              body: string | null;
            }>;
            for (const ch of children) {
              htmlParts.push(`<h3>${ch.name.trim()}</h3>`);
              if (ch.body && ch.body.trim()) {
                htmlParts.push(ch.body.trim());
              }
            }
          }

          out.push({
            lang: "ENG",
            book,
            slug: toSlug(name),
            title: name,
            engName: name,
            parentClass,
            source: String(r.source || book).trim(),
            body: htmlParts.join("\n"),
            translator: "",
          });
        }
      } finally {
        db.close();
      }
    }
  }

  const ruSubtypeBySlug = new Map<string, string>();
  const tPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(tPath)) {
    const tdb = __openCachedRoDb(Database, tPath, { readonly: true });
    try {
      const rows = tdb
        .prepare(
          `SELECT url, name, subtype
           FROM ru_sections
           WHERE type = 'class_archetype'
             AND (parent_id IS NULL OR (LOWER(TRIM(COALESCE(type, ''))) = 'domain' AND LOWER(TRIM(COALESCE(subtype, ''))) = 'subdomain'))
             AND COALESCE(TRIM(subtype), '') <> ''`
        )
        .all() as Array<{ url: string | null; name: string | null; subtype: string }>;
      for (const r of rows) {
        const sl = toSlug(r.url || r.name || "");
        if (sl) ruSubtypeBySlug.set(sl, r.subtype.trim());
      }
    } finally {
      tdb.close();
    }
  }

  for (const ru of getDbEntriesByCategory("class_archetype")) {
    if (ru.lang !== "RU") continue;
    const engPeer = out.find(
      (e) => e.lang === "ENG" && e.book === ru.book && e.slug === ru.slug
    );
    out.push({
      lang: "RU",
      book: ru.book,
      slug: ru.slug,
      title: ru.title,
      engName: ru.engName || engPeer?.engName || "",
      parentClass: ruSubtypeBySlug.get(ru.slug) || engPeer?.parentClass || "",
      source: engPeer?.source || ru.book,
      body: ru.body,
      translator: ru.translator || "",
    });
  }

  cachedClassArchetypes = out;
  return out;
}
export interface DbCreatureEntry {
  lang: "RU" | "ENG";
  book: string;
  slug: string;
  title: string;
  engName: string;
  translator: string;
  subtype: string;
  data: Record<string, any>;
}

let cachedCreatures: DbCreatureEntry[] | null = null;

export function getDbCreatures(): DbCreatureEntry[] {
  if (cachedCreatures) return cachedCreatures;

  const out: DbCreatureEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const tableNames = new Set(
          (
            db
              .prepare(`SELECT name FROM sqlite_master WHERE type = 'table'`)
              .all() as Array<{ name: string }>
          ).map((t) => t.name)
        );
        if (!tableNames.has("sections") || !tableNames.has("creature_details")) {
          continue;
        }

        const hasSpells = tableNames.has("creature_spells");
        const rows = db
          .prepare(
            `SELECT
               d.*,
               s.section_id AS sec_id, s.lft, s.rgt, s.subtype,
               s.name AS sec_name, s.source AS sec_source,
               s.description AS sec_description, s.body AS sec_body
             FROM sections s
             LEFT JOIN creature_details d ON d.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'creature'
               AND LOWER(TRIM(COALESCE(s.subtype, ''))) <> 'npc'
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        const spellStmt = hasSpells
          ? db.prepare(
              `SELECT name, body FROM creature_spells
               WHERE section_id = ? ORDER BY creature_spells_id ASC`
            )
          : null;

        const childStmt = db.prepare(
          `SELECT name, body FROM sections
           WHERE lft > ? AND rgt < ?
             AND COALESCE(TRIM(name), '') <> ''
           ORDER BY lft ASC`
        );

        for (const r of rows) {
          const book =
            r.sec_source && String(r.sec_source).trim()
              ? normalizeBookSlug(String(r.sec_source))
              : fallbackBook;
          const name = String(r.sec_name || "").trim();
          const subtype = String(r.subtype || "").trim();

          const spells: Array<Record<string, string>> = [];
          if (spellStmt) {
            for (const sp of spellStmt.all(r.sec_id) as Array<{
              name: string | null;
              body: string | null;
            }>) {
              if (sp.name && sp.body) {
                spells.push({ [sp.name.trim()]: sp.body.trim() });
              }
            }
          }

          const bodyParts: string[] = [];
          if (r.sec_body && String(r.sec_body).trim()) {
            bodyParts.push(String(r.sec_body).trim());
          }
          if (r.lft != null && r.rgt != null) {
            for (const ch of childStmt.all(r.lft, r.rgt) as Array<{
              name: string;
              body: string | null;
            }>) {
              bodyParts.push(`<h3>${ch.name.trim()}</h3>`);
              if (ch.body && ch.body.trim()) {
                bodyParts.push(ch.body.trim());
              }
            }
          }

          const data: Record<string, any> = {
            ...r,
            name,
            engName: name,
            subtype,
            source: String(r.sec_source || book).trim(),
            description: String(r.sec_description || "").trim(),
            body: bodyParts.join("\n"),
            spells,
          };

          out.push({
            lang: "ENG",
            book,
            slug: toSlug(name),
            title: name,
            engName: name,
            translator: "",
            subtype,
            data,
          });
        }
      } finally {
        db.close();
      }
    }
  }

  const tPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(tPath)) {
    const tdb = __openCachedRoDb(Database, tPath, { readonly: true });
    try {
      const hasTables = tdb
        .prepare(
          `SELECT COUNT(*) AS cnt FROM sqlite_master
           WHERE type = 'table' AND name IN ('ru_sections', 'ru_creature_details')`
        )
        .get() as { cnt: number };

      if (hasTables.cnt === 2) {
        const rows = tdb
          .prepare(
            `SELECT
               s.subtype, s.name, s.source, s.description, s.body, s.url, s.source_key, s.translator,
               d.*
             FROM ru_sections s
             LEFT JOIN ru_creature_details d ON d.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'creature'
               AND (s.parent_id IS NULL OR (LOWER(TRIM(COALESCE(s.type, ''))) = 'domain' AND LOWER(TRIM(COALESCE(s.subtype, ''))) = 'subdomain'))
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        for (const r of rows) {
          const book = normalizeBookSlug(String(r.source || "bestiary_1"));
          const slug = toSlug(String(r.url || r.name || r.source_key || "creature"));
          const engPeer =
            out.find((e) => e.lang === "ENG" && e.book === book && e.slug === slug) ??
            out.find((e) => e.lang === "ENG" && e.slug === slug);

          const ruDetails: Record<string, any> = {};
          for (const [k, v] of Object.entries(r)) {
            if (k === "creature_details_id" || k === "section_id") continue;
            if (v !== null && v !== undefined && String(v).trim() !== "") {
              ruDetails[k] = String(v).trim();
            }
          }

          out.push({
            lang: "RU",
            book,
            slug,
            title: String(r.name || slug).trim(),
            engName: engPeer?.engName || "",
            translator: String(r.translator || "").trim(),
            subtype: String(r.subtype || r.creature_type || engPeer?.subtype || "").trim(),
            data: {
              ...ruDetails,
              name: String(r.name || slug).trim(),
              name_ru: String(r.name || slug).trim(),
              engName: engPeer?.engName || "",
              description: String(r.description || "").trim(),
              body_ru: String(r.body || "").trim(),
              translator: String(r.translator || "").trim(),
            },
          });
        }
      }
    } finally {
      tdb.close();
    }
  }

  cachedCreatures = out;
  return out;
}
export interface DbItemEntry {
  lang: "RU" | "ENG";
  book: string;
  slug: string;
  title: string;
  engName: string;
  translator: string;
  subtype: string;
  aura: string;
  slot: string;
  cl: string;
  price: string;
  weight: string;
  misc: Record<string, Record<string, string>>;
  body: string;
}

let cachedItems: DbItemEntry[] | null = null;

export function getDbItems(): DbItemEntry[] {
  if (cachedItems) return cachedItems;

  const out: DbItemEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const tableNames = new Set(
          (
            db
              .prepare(`SELECT name FROM sqlite_master WHERE type = 'table'`)
              .all() as Array<{ name: string }>
          ).map((t) => t.name)
        );
        if (!tableNames.has("sections") || !tableNames.has("item_details")) {
          continue;
        }

        const hasMisc = tableNames.has("item_misc");
        const rows = db
          .prepare(
            `SELECT
               s.section_id, s.lft, s.rgt, s.subtype, s.name, s.source,
               s.description, s.body,
               d.aura, d.slot, d.cl, d.price, d.weight
             FROM sections s
             LEFT JOIN item_details d ON d.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'item'
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        const miscStmt = hasMisc
          ? db.prepare(
              `SELECT field, subsection, value
               FROM item_misc
               WHERE section_id = ?
               ORDER BY item_misc_id ASC`
            )
          : null;

        const childStmt = db.prepare(
          `SELECT name, body
           FROM sections
           WHERE lft > ? AND rgt < ?
             AND COALESCE(TRIM(name), '') <> ''
           ORDER BY lft ASC`
        );

        for (const r of rows) {
          const book =
            r.source && String(r.source).trim()
              ? normalizeBookSlug(String(r.source))
              : fallbackBook;
          const name = String(r.name || "").trim();

          const misc: Record<string, Record<string, string>> = {};
          if (miscStmt) {
            for (const m of miscStmt.all(r.section_id) as Array<{
              field: string | null;
              subsection: string | null;
              value: string | null;
            }>) {
              const field = (m.field || "").trim();
              const val = (m.value || "").trim();
              if (!field || !val) continue;
              const group = (m.subsection || "null").trim() || "null";
              if (!misc[group]) misc[group] = {};
              misc[group][field] = val;
            }
          }

          const bodyParts: string[] = [];
          if (r.description && String(r.description).trim()) {
            bodyParts.push(`<p><em>${String(r.description).trim()}</em></p>`);
          }
          if (r.body && String(r.body).trim()) {
            bodyParts.push(String(r.body).trim());
          }
          if (r.lft != null && r.rgt != null) {
            for (const ch of childStmt.all(r.lft, r.rgt) as Array<{
              name: string;
              body: string | null;
            }>) {
              bodyParts.push(`<h3>${ch.name.trim()}</h3>`);
              if (ch.body && ch.body.trim()) {
                bodyParts.push(ch.body.trim());
              }
            }
          }

          out.push({
            lang: "ENG",
            book,
            slug: toSlug(name),
            title: name,
            engName: name,
            translator: "",
            subtype: String(r.subtype || "").trim(),
            aura: String(r.aura || "").trim(),
            slot: String(r.slot || "").trim(),
            cl: String(r.cl || "").trim(),
            price: String(r.price || "").trim(),
            weight: String(r.weight || "").trim(),
            misc,
            body: bodyParts.join("\n"),
          });
        }
      } finally {
        db.close();
      }
    }
  }

  const tPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(tPath)) {
    const tdb = __openCachedRoDb(Database, tPath, { readonly: true });
    try {
      const hasTables = tdb
        .prepare(
          `SELECT COUNT(*) AS cnt FROM sqlite_master
           WHERE type = 'table' AND name IN ('ru_sections', 'ru_item_details')`
        )
        .get() as { cnt: number };

      if (hasTables.cnt === 2) {
        const rows = tdb
          .prepare(
            `SELECT
               s.subtype, s.name, s.source, s.description, s.body, s.url, s.source_key, s.translator,
               d.aura, d.slot, d.cl, d.price, d.weight, d.requirements, d.skill, d.cr_increase, d.cost
             FROM ru_sections s
             LEFT JOIN ru_item_details d ON d.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'item'
               AND (s.parent_id IS NULL OR (LOWER(TRIM(COALESCE(s.type, ''))) = 'domain' AND LOWER(TRIM(COALESCE(s.subtype, ''))) = 'subdomain'))
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        for (const r of rows) {
          const book = normalizeBookSlug(String(r.source || "core_rulebook"));
          const slug = toSlug(String(r.url || r.name || r.source_key || "item"));
          const engPeer =
            out.find((e) => e.lang === "ENG" && e.book === book && e.slug === slug) ??
            out.find((e) => e.lang === "ENG" && e.slug === slug);

          out.push({
            ...(engPeer || {}),
            lang: "RU",
            book,
            slug,
            title: String(r.name || slug).trim(),
            engName: engPeer?.engName || "",
            translator: String(r.translator || "").trim(),
            subtype: String(r.subtype || engPeer?.subtype || "mundane").trim(),
            source: String(r.source || book).trim(),
            aura: String(r.aura || "").trim(),
            slot: String(r.slot || "").trim(),
            cl: String(r.cl || "").trim(),
            price: String(r.price || "").trim(),
            weight: String(r.weight || "").trim(),
            requirements: String(r.requirements || "").trim(),
            skill: String(r.skill || "").trim(),
            crIncrease: String(r.cr_increase || "").trim(),
            cost: String(r.cost || "").trim(),
            description: String(r.description || "").trim(),
            body: String(r.body || "").trim(),
          } as any);
        }
      }
    } finally {
      tdb.close();
    }
  }

  cachedItems = out;
  return out;
}
export interface DbRaceEntry {
  lang: "RU" | "ENG";
  book: string;
  slug: string;
  title: string;
  engName: string;
  translator: string;
  subtype: string;
  body: string;
}

let cachedRaces: DbRaceEntry[] | null = null;

export function getDbRaces(): DbRaceEntry[] {
  if (cachedRaces) return cachedRaces;

  const out: DbRaceEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const hasSections = db
          .prepare(
            `SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sections'`
          )
          .get();
        if (!hasSections) continue;

        const rows = db
          .prepare(
            `SELECT section_id, lft, rgt, subtype, name, source, description, body
             FROM sections
             WHERE LOWER(TRIM(type)) = 'race'
               AND COALESCE(TRIM(name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        const childStmt = db.prepare(
          `SELECT name, body
           FROM sections
           WHERE lft > ? AND rgt < ?
             AND COALESCE(TRIM(name), '') <> ''
           ORDER BY lft ASC`
        );

        for (const r of rows) {
          const book =
            r.source && String(r.source).trim()
              ? normalizeBookSlug(String(r.source))
              : fallbackBook;
          const name = String(r.name || "").trim();

          const bodyParts: string[] = [];
          if (r.description && String(r.description).trim()) {
            bodyParts.push(`<p><em>${String(r.description).trim()}</em></p>`);
          }
          if (r.body && String(r.body).trim()) {
            bodyParts.push(String(r.body).trim());
          }
          if (r.lft != null && r.rgt != null) {
            for (const ch of childStmt.all(r.lft, r.rgt) as Array<{
              name: string;
              body: string | null;
            }>) {
              bodyParts.push(`<h3>${ch.name.trim()}</h3>`);
              if (ch.body && ch.body.trim()) {
                bodyParts.push(ch.body.trim());
              }
            }
          }

          out.push({
            lang: "ENG",
            book,
            slug: toSlug(name),
            title: name,
            engName: name,
            translator: "",
            subtype: String(r.subtype || "").trim(),
            body: bodyParts.join("\n"),
          });
        }
      } finally {
        db.close();
      }
    }
  }

  for (const ru of getDbEntriesByCategory("race")) {
    if (ru.lang !== "RU") continue;
    const engPeer = out.find(
      (e) => e.lang === "ENG" && e.book === ru.book && e.slug === ru.slug
    );
    out.push({
      lang: "RU",
      book: ru.book,
      slug: ru.slug,
      title: ru.title,
      engName: ru.engName || engPeer?.engName || "",
      translator: ru.translator || "",
      subtype: engPeer?.subtype || "",
      body: ru.body,
    });
  }

  cachedRaces = out;
  return out;
}
export interface DbRacialTraitEntry {
  lang: "RU" | "ENG";
  book: string;
  slug: string;
  title: string;
  engName: string;
  translator: string;
  raceFolder: string;
  isBase: boolean;
  source: string;
  body: string;
}

let cachedRacialTraits: DbRacialTraitEntry[] | null = null;

export function getDbRacialTraits(): DbRacialTraitEntry[] {
  if (cachedRacialTraits) return cachedRacialTraits;

  const out: DbRacialTraitEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const hasSections = db
          .prepare(
            `SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sections'`
          )
          .get();
        if (!hasSections) continue;

        const rows = db
          .prepare(
            `SELECT
               s.section_id, s.lft, s.rgt, s.subtype, s.name, s.source,
               s.description, s.body, p.name AS parent_name
             FROM sections s
             LEFT JOIN sections p ON p.section_id = s.parent_id
             WHERE LOWER(TRIM(s.type)) = 'racial_trait'
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        const childStmt = db.prepare(
          `SELECT name, body
           FROM sections
           WHERE lft > ? AND rgt < ?
             AND COALESCE(TRIM(name), '') <> ''
           ORDER BY lft ASC`
        );

        for (const r of rows) {
          const book =
            r.source && String(r.source).trim()
              ? normalizeBookSlug(String(r.source))
              : fallbackBook;
          const name = String(r.name || "").trim();
          const subtype = String(r.subtype || "").trim();
          const parentName = String(r.parent_name || "").trim();
          const raceFolder = subtype || parentName || "—";
          const isBase = !/alt/i.test(`${subtype} ${parentName}`);

          const bodyParts: string[] = [];
          if (r.description && String(r.description).trim()) {
            bodyParts.push(`<p><em>${String(r.description).trim()}</em></p>`);
          }
          if (r.body && String(r.body).trim()) {
            bodyParts.push(String(r.body).trim());
          }
          if (r.lft != null && r.rgt != null) {
            for (const ch of childStmt.all(r.lft, r.rgt) as Array<{
              name: string;
              body: string | null;
            }>) {
              bodyParts.push(`<h3>${ch.name.trim()}</h3>`);
              if (ch.body && ch.body.trim()) {
                bodyParts.push(ch.body.trim());
              }
            }
          }

          out.push({
            lang: "ENG",
            book,
            slug: toSlug(name),
            title: name,
            engName: name,
            translator: "",
            raceFolder,
            isBase,
            source: String(r.source || book).trim(),
            body: bodyParts.join("\n"),
          });
        }
      } finally {
        db.close();
      }
    }
  }

  for (const ru of getDbEntriesByCategory("racial_trait")) {
    if (ru.lang !== "RU") continue;
    const engPeer = out.find(
      (e) => e.lang === "ENG" && e.book === ru.book && e.slug === ru.slug
    );
    out.push({
      lang: "RU",
      book: ru.book,
      slug: ru.slug,
      title: ru.title,
      engName: ru.engName || engPeer?.engName || "",
      translator: ru.translator || "",
      raceFolder: engPeer?.raceFolder || "—",
      isBase: engPeer?.isBase ?? false,
      source: engPeer?.source || ru.book,
      body: ru.body,
    });
  }

  cachedRacialTraits = out;
  return out;
}
export interface DbSkillEntry {
  lang: "RU" | "ENG";
  book: string;
  slug: string;
  title: string;
  engName: string;
  translator: string;
  attribute: string;
  trainedOnly: boolean;
  armorCheckPenalty: boolean;
  source: string;
  description: string;
  body: string;
}

let cachedSkills: DbSkillEntry[] | null = null;

function toBoolFlag(val: unknown): boolean {
  if (val === true || val === 1) return true;
  const s = String(val ?? "").trim().toLowerCase();
  return s === "1" || s === "true" || s === "yes";
}

export function getDbSkills(): DbSkillEntry[] {
  if (cachedSkills) return cachedSkills;

  const out: DbSkillEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const tableNames = new Set(
          (
            db
              .prepare(`SELECT name FROM sqlite_master WHERE type = 'table'`)
              .all() as Array<{ name: string }>
          ).map((t) => t.name)
        );
        if (!tableNames.has("sections")) continue;
        const hasAttrs = tableNames.has("skill_attributes");

        const rows = db
          .prepare(
            `SELECT
               s.section_id, s.lft, s.rgt, s.name, s.source, s.description, s.body,
               ${hasAttrs ? "a.attribute, a.armor_check_penalty, a.trained_only" : "'' AS attribute, 0 AS armor_check_penalty, 0 AS trained_only"}
             FROM sections s
             ${hasAttrs ? "LEFT JOIN skill_attributes a ON a.section_id = s.section_id" : ""}
             WHERE LOWER(TRIM(s.type)) = 'skill'
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        const childStmt = db.prepare(
          `SELECT name, body
           FROM sections
           WHERE lft > ? AND rgt < ?
             AND COALESCE(TRIM(name), '') <> ''
           ORDER BY lft ASC`
        );

        for (const r of rows) {
          const book =
            r.source && String(r.source).trim()
              ? normalizeBookSlug(String(r.source))
              : fallbackBook;
          const name = String(r.name || "").trim();

          const bodyParts: string[] = [];
          if (r.body && String(r.body).trim()) {
            bodyParts.push(String(r.body).trim());
          }
          if (r.lft != null && r.rgt != null) {
            for (const ch of childStmt.all(r.lft, r.rgt) as Array<{
              name: string;
              body: string | null;
            }>) {
              bodyParts.push(`<h3>${ch.name.trim()}</h3>`);
              if (ch.body && ch.body.trim()) {
                bodyParts.push(ch.body.trim());
              }
            }
          }

          out.push({
            lang: "ENG",
            book,
            slug: toSlug(name),
            title: name,
            engName: name,
            translator: "",
            attribute: String(r.attribute || "").trim(),
            trainedOnly: toBoolFlag(r.trained_only),
            armorCheckPenalty: toBoolFlag(r.armor_check_penalty),
            source: String(r.source || book).trim(),
            description: String(r.description || "").trim(),
            body: bodyParts.join("\n"),
          });
        }
      } finally {
        db.close();
      }
    }
  }

  const tPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(tPath)) {
    const tdb = __openCachedRoDb(Database, tPath, { readonly: true });
    try {
      const hasTables = tdb
        .prepare(
          `SELECT COUNT(*) AS cnt FROM sqlite_master
           WHERE type = 'table' AND name IN ('ru_sections', 'ru_skill_attributes')`
        )
        .get() as { cnt: number };

      if (hasTables.cnt === 2) {
        const childMap = loadRuChildMap(tdb);
        const rows = tdb
          .prepare(
            `SELECT
               s.section_id, s.name, s.source, s.description, s.body,
               s.url, s.source_key, s.translator,
               a.attribute, a.trained_only, a.armor_check_penalty
             FROM ru_sections s
             LEFT JOIN ru_skill_attributes a ON a.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'skill'
               AND (s.parent_id IS NULL OR (LOWER(TRIM(COALESCE(s.type, ''))) = 'domain' AND LOWER(TRIM(COALESCE(s.subtype, ''))) = 'subdomain'))
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        for (const r of rows) {
          const book = normalizeBookSlug(String(r.source || "core_rulebook"));
          const slug = toSlug(String(r.url || r.name || r.source_key || "skill"));
          const engPeer =
            out.find((e) => e.lang === "ENG" && e.book === book && e.slug === slug) ??
            out.find((e) => e.lang === "ENG" && e.slug === slug);
          const unlockHtml = childMap.get(Number(r.section_id)) || "";
          const fullBody = [String(r.body || "").trim(), unlockHtml]
            .filter(Boolean)
            .join("\n");

          out.push({
            ...(engPeer || {}),
            lang: "RU",
            book,
            slug,
            title: String(r.name || slug).trim(),
            engName: engPeer?.engName || "",
            translator: String(r.translator || "").trim(),
            attribute: String(r.attribute || engPeer?.attribute || "").trim(),
            trainedOnly: Boolean(r.trained_only),
            armorCheckPenalty: Boolean(r.armor_check_penalty),
            description: String(r.description || "").trim(),
            body: fullBody,
          } as any);
        }
      }
    } finally {
      tdb.close();
    }
  }

  cachedSkills = out;
  return out;
}
export interface SpellEffectRow {
  name: string;
  text: string;
}

export interface DbSpellEntry {
  lang: "RU" | "ENG";
  book: string;
  slug: string;
  title: string;
  engName: string;
  translator: string;
  source: string;
  description: string;
  school: string;
  subschoolText: string;
  descriptorText: string;
  levelText: string;
  castingTime: string;
  componentText: string;
  range: string;
  effects: SpellEffectRow[];
  duration: string;
  savingThrow: string;
  spellResistance: string;
  body: string;
}

let cachedSpells: DbSpellEntry[] | null = null;

export function getDbSpells(): DbSpellEntry[] {
  if (cachedSpells) return cachedSpells;

  const out: DbSpellEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const tableNames = new Set(
          (
            db
              .prepare(`SELECT name FROM sqlite_master WHERE type = 'table'`)
              .all() as Array<{ name: string }>
          ).map((t) => t.name)
        );
        if (!tableNames.has("sections") || !tableNames.has("spell_details")) {
          continue;
        }

        const hasEffects = tableNames.has("spell_effects");
        const rows = db
          .prepare(
            `SELECT
               s.section_id, s.lft, s.rgt, s.name, s.source, s.description, s.body,
               d.school, d.subschool_text, d.descriptor_text, d.level_text,
               d.component_text, d.casting_time, d.range, d.duration,
               d.saving_throw, d.spell_resistance
             FROM sections s
             LEFT JOIN spell_details d ON d.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'spell'
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        const effectStmt = hasEffects
          ? db.prepare(
              `SELECT name, description
               FROM spell_effects
               WHERE section_id = ?
               ORDER BY spell_effect_id ASC`
            )
          : null;

        const childStmt = db.prepare(
          `SELECT name, body
           FROM sections
           WHERE lft > ? AND rgt < ?
             AND COALESCE(TRIM(name), '') <> ''
           ORDER BY lft ASC`
        );

        for (const r of rows) {
          const book =
            r.source && String(r.source).trim()
              ? normalizeBookSlug(String(r.source))
              : fallbackBook;
          const name = String(r.name || "").trim();

          const effects: SpellEffectRow[] = [];
          if (effectStmt) {
            for (const ef of effectStmt.all(r.section_id) as Array<{
              name: string | null;
              description: string | null;
            }>) {
              const efName = (ef.name || "").trim();
              const efText = (ef.description || "").trim();
              if (efName && efText) {
                effects.push({ name: efName, text: efText });
              }
            }
          }

          const bodyParts: string[] = [];
          if (r.body && String(r.body).trim()) {
            bodyParts.push(String(r.body).trim());
          }
          if (r.lft != null && r.rgt != null) {
            for (const ch of childStmt.all(r.lft, r.rgt) as Array<{
              name: string;
              body: string | null;
            }>) {
              bodyParts.push(`<h3>${ch.name.trim()}</h3>`);
              if (ch.body && ch.body.trim()) {
                bodyParts.push(ch.body.trim());
              }
            }
          }

          out.push({
            lang: "ENG",
            book,
            slug: toSlug(name),
            title: name,
            engName: name,
            translator: "",
            source: String(r.source || book).trim(),
            description: String(r.description || "").trim(),
            school: String(r.school || "").trim(),
            subschoolText: String(r.subschool_text || "").trim(),
            descriptorText: String(r.descriptor_text || "").trim(),
            levelText: String(r.level_text || "").trim(),
            castingTime: String(r.casting_time || "").trim(),
            componentText: String(r.component_text || "").trim(),
            range: String(r.range || "").trim(),
            effects,
            duration: String(r.duration || "").trim(),
            savingThrow: String(r.saving_throw || "").trim(),
            spellResistance: String(r.spell_resistance || "").trim(),
            body: bodyParts.join("\n"),
          });
        }
      } finally {
        db.close();
      }
    }
  }

  const tPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(tPath)) {
    const tdb = __openCachedRoDb(Database, tPath, { readonly: true });
    try {
      const hasTables = tdb
        .prepare(
          `SELECT COUNT(*) AS cnt FROM sqlite_master
           WHERE type = 'table' AND name IN ('ru_sections', 'ru_spell_details')`
        )
        .get() as { cnt: number };

      if (hasTables.cnt === 2) {
        const rows = tdb
          .prepare(
            `SELECT
               s.subtype, s.name, s.source, s.description, s.body, s.url, s.source_key, s.translator,
               d.school, d.subschool_text, d.descriptor_text, d.level_text,
               d.component_text, d.casting_time, d.range, d.duration,
               d.saving_throw, d.spell_resistance
             FROM ru_sections s
             LEFT JOIN ru_spell_details d ON d.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'spell'
               AND (s.parent_id IS NULL OR (LOWER(TRIM(COALESCE(s.type, ''))) = 'domain' AND LOWER(TRIM(COALESCE(s.subtype, ''))) = 'subdomain'))
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        for (const r of rows) {
          const book = normalizeBookSlug(String(r.source || "core_rulebook"));
          const slug = toSlug(String(r.url || r.name || r.source_key || "spell"));
          const engPeer =
            out.find((e) => e.lang === "ENG" && e.book === book && e.slug === slug) ??
            out.find((e) => e.lang === "ENG" && e.slug === slug);

          const school = String(r.school || r.subtype || "").trim();
          const subschool = String(r.subschool_text || "").trim();
          const descriptors = String(r.descriptor_text || "").trim();

          let cleanBody = String(r.body || "").trim();
          const takeLine = (lbl: string) => {
            const rx = new RegExp(`\\x3cp\\x3e\\x3cb\\x3e${lbl}:\\x3c\\/b\\x3e\\s*([\\s\\S]*?)\\x3c\\/p\\x3e`, "i");
            const m = cleanBody.match(rx);
            if (!m) return "";
            cleanBody = cleanBody.replace(m[0], "").trim();
            return m[1].trim();
          };
          const target = takeLine("\u0426\u0435\u043b\u044c");
          const area = takeLine("\u041e\u0431\u043b\u0430\u0441\u0442\u044c");
          const effect = takeLine("\u042d\u0444\u0444\u0435\u043a\u0442");

          out.push({
            ...(engPeer || {}),
            lang: "RU",
            book,
            slug,
            title: String(r.name || slug).trim(),
            engName: engPeer?.engName || "",
            translator: String(r.translator || "").trim(),
            source: String(r.source || book).trim(),
            school,
            subschool,
            subschoolText: subschool,
            descriptors,
            descriptorText: descriptors,
            levelText: String(r.level_text || "").trim(),
            level: String(r.level_text || "").trim(),
            castingTime: String(r.casting_time || "").trim(),
            components: String(r.component_text || "").trim(),
            componentText: String(r.component_text || "").trim(),
            range: String(r.range || "").trim(),
            target,
            area,
            effect,
            effects: [],
            spellEffects: [],
            duration: String(r.duration || "").trim(),
            savingThrow: String(r.saving_throw || "").trim(),
            spellResistance: String(r.spell_resistance || "").trim(),
            description: String(r.description || "").trim(),
            body: cleanBody,
          } as any);
        }
      }
    } finally {
      tdb.close();
    }
  }

  cachedSpells = out;
  return out;
}
export interface DbTraitEntry {
  lang: "RU" | "ENG";
  book: string;
  slug: string;
  title: string;
  engName: string;
  translator: string;
  subtype: string;
  source: string;
  description: string;
  body: string;
}

let cachedTraits: DbTraitEntry[] | null = null;

export function getDbTraits(): DbTraitEntry[] {
  if (cachedTraits) return cachedTraits;

  const out: DbTraitEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const hasSections = db
          .prepare(
            `SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'sections'`
          )
          .get();
        if (!hasSections) continue;

        const rows = db
          .prepare(
            `SELECT section_id, lft, rgt, subtype, name, source, description, body
             FROM sections
             WHERE LOWER(TRIM(type)) = 'trait'
               AND COALESCE(TRIM(name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        const childStmt = db.prepare(
          `SELECT name, body
           FROM sections
           WHERE lft > ? AND rgt < ?
             AND COALESCE(TRIM(name), '') <> ''
           ORDER BY lft ASC`
        );

        for (const r of rows) {
          const book =
            r.source && String(r.source).trim()
              ? normalizeBookSlug(String(r.source))
              : fallbackBook;
          const name = String(r.name || "").trim();

          const bodyParts: string[] = [];
          if (r.body && String(r.body).trim()) {
            bodyParts.push(String(r.body).trim());
          }
          if (r.lft != null && r.rgt != null) {
            for (const ch of childStmt.all(r.lft, r.rgt) as Array<{
              name: string;
              body: string | null;
            }>) {
              bodyParts.push(`<h3>${ch.name.trim()}</h3>`);
              if (ch.body && ch.body.trim()) {
                bodyParts.push(ch.body.trim());
              }
            }
          }

          out.push({
            lang: "ENG",
            book,
            slug: toSlug(name),
            title: name,
            engName: name,
            translator: "",
            subtype: String(r.subtype || "").trim(),
            source: String(r.source || book).trim(),
            description: String(r.description || "").trim(),
            body: bodyParts.join("\n"),
          });
        }
      } finally {
        db.close();
      }
    }
  }

  const tPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(tPath)) {
    const tdb = __openCachedRoDb(Database, tPath, { readonly: true });
    try {
      const hasRuSec = tdb
        .prepare(
          "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'ru_sections'"
        )
        .get();
      if (hasRuSec) {
        const ruRows = tdb
          .prepare(
            `SELECT subtype, name, source, description, body, url, source_key, translator
             FROM ru_sections
             WHERE LOWER(TRIM(type)) = 'trait'
               AND (parent_id IS NULL OR (LOWER(TRIM(COALESCE(type, ''))) = 'domain' AND LOWER(TRIM(COALESCE(subtype, ''))) = 'subdomain'))
               AND COALESCE(TRIM(name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        for (const r of ruRows) {
          const rawSrc = String(r.source || "other").trim();
          const book = toSlug(rawSrc, "other");
          const slug = toSlug(String(r.url || r.name || r.source_key || "trait"));
          const engPeer =
            out.find((e) => e.lang === "ENG" && e.book === book && e.slug === slug) ??
            out.find((e) => e.lang === "ENG" && e.slug === slug);

          out.push({
            lang: "RU",
            book,
            slug,
            title: String(r.name || slug).trim(),
            engName: engPeer?.engName || "",
            translator: String(r.translator || "").trim(),
            subtype: String(r.subtype || engPeer?.subtype || "").trim(),
            source: rawSrc,
            description: String(r.description || "").trim(),
            body: String(r.body || "").trim(),
          });
        }
      }
    } finally {
      tdb.close();
    }
  }

  cachedTraits = out;
  return out;
}
export interface DbTrapEntry {
  lang: "RU" | "ENG";
  book: string;
  slug: string;
  title: string;
  engName: string;
  translator: string;
  subtype: string;
  source: string;
  cr: string;
  trapType: string;
  perception: string;
  disableDevice: string;
  duration: string;
  effect: string;
  trigger: string;
  reset: string;
  body: string;
}

let cachedTraps: DbTrapEntry[] | null = null;

export function getDbTraps(): DbTrapEntry[] {
  if (cachedTraps) return cachedTraps;

  const out: DbTrapEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const hasTables = db
          .prepare(
            `SELECT COUNT(*) AS cnt FROM sqlite_master
             WHERE type = 'table' AND name IN ('sections', 'trap_details')`
          )
          .get() as { cnt: number };
        if (hasTables.cnt < 2) continue;

        const rows = db
          .prepare(
            `SELECT
               s.subtype, s.name, s.source, s.description, s.body,
               d.cr, d.trap_type, d.perception, d.disable_device,
               d.duration, d.effect, d.trigger, d.reset
             FROM sections s
             LEFT JOIN trap_details d ON d.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'trap'
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        for (const r of rows) {
          const book =
            r.source && String(r.source).trim()
              ? normalizeBookSlug(String(r.source))
              : fallbackBook;
          const name = String(r.name || "").trim();

          out.push({
            lang: "ENG",
            book,
            slug: toSlug(name),
            title: name,
            engName: name,
            translator: "",
            subtype: String(r.subtype || "").trim(),
            source: String(r.source || book).trim(),
            cr: String(r.cr ?? "").trim(),
            trapType: String(r.trap_type ?? "").trim(),
            perception: String(r.perception ?? "").trim(),
            disableDevice: String(r.disable_device ?? "").trim(),
            duration: String(r.duration ?? "").trim(),
            effect: String(r.effect ?? "").trim(),
            trigger: String(r.trigger ?? "").trim(),
            reset: String(r.reset ?? "").trim(),
            body: formatEngHtml(String(r.description ?? ""), String(r.body ?? "")),
          });
        }
      } finally {
        db.close();
      }
    }
  }

  const tPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(tPath)) {
    const tdb = __openCachedRoDb(Database, tPath, { readonly: true });
    try {
      const hasTables = tdb
        .prepare(
          `SELECT COUNT(*) AS cnt FROM sqlite_master
           WHERE type = 'table' AND name IN ('ru_sections', 'ru_trap_details')`
        )
        .get() as { cnt: number };

      if (hasTables.cnt === 2) {
        const rows = tdb
          .prepare(
            `SELECT
               s.subtype, s.name, s.source, s.description, s.body, s.url, s.source_key, s.translator,
               d.cr, d.trap_type, d.perception, d.disable_device,
               d.duration, d.effect, d.trigger, d.reset
             FROM ru_sections s
             LEFT JOIN ru_trap_details d ON d.section_id = s.section_id
             WHERE LOWER(TRIM(s.type)) = 'trap'
               AND (s.parent_id IS NULL OR (LOWER(TRIM(COALESCE(s.type, ''))) = 'domain' AND LOWER(TRIM(COALESCE(s.subtype, ''))) = 'subdomain'))
               AND COALESCE(TRIM(s.name), '') <> ''`
          )
          .all() as Array<Record<string, any>>;

        for (const r of rows) {
          const book = normalizeBookSlug(String(r.source || "core_rulebook"));
          const slug = toSlug(String(r.url || r.name || r.source_key || "trap"));
          const engPeer =
            out.find((e) => e.lang === "ENG" && e.book === book && e.slug === slug) ??
            out.find((e) => e.lang === "ENG" && (e.slug === slug || e.slug === `${slug}_trap`));

          out.push({
            lang: "RU",
            book,
            slug,
            title: String(r.name || slug).trim(),
            engName: engPeer?.engName || "",
            translator: String(r.translator || "").trim(),
            subtype: String(r.trap_type || r.subtype || engPeer?.subtype || "").trim(),
            source: String(r.source || book).trim(),
            cr: String(r.cr ?? "").trim(),
            trapType: String(r.trap_type || r.subtype || "").trim(),
            perception: String(r.perception ?? "").trim(),
            disableDevice: String(r.disable_device ?? "").trim(),
            duration: String(r.duration ?? "").trim(),
            effect: String(r.effect ?? "").trim(),
            trigger: String(r.trigger ?? "").trim(),
            reset: String(r.reset ?? "").trim(),
            body: formatEngHtml(String(r.description ?? ""), String(r.body ?? "")),
          });
        }
      }
    } finally {
      tdb.close();
    }
  }

  cachedTraps = out;
  return out;
}

export interface DbRuleEntry {
  lang: string;
  book: string;
  slug: string;
  title: string;
  engName: string;
  translator: string;
  body: string;
  engBody?: string;
  ruBody?: string;
}

const RULE_SLUG_ALIASES: Record<string, string> = {
  rules_archetype: "archetype",
  bestiary_description: "introduction",
  ability: "ability_scores",
  bestiary_animal_companion_description: "animal_companion",
  common_dictionary: "common_terms",
  game_example: "example",
  magic_items_armor: "armor",
  magic_items_artifacts: "artifacts",
  magic_items_magic_item_creation: "magic_item_creation",
  magic_items_magic_item_descriptions: "magic_item_descriptions",
  magic_items_magic_items_on_the_body: "magic_items_on_the_body",
  magic_items_potions: "potions",
  magic_items_rings: "rings",
  magic_items_rods: "rods",
  magic_items_saving_throws_against_magic_item_powers: "saving_throws_against_magic_item_powers",
  magic_items_scrolls: "scrolls",
  magic_items_staves: "staves",
  magic_items_wands: "wands",
  magic_items_weapons: "weapons",
  rules_class: "classes",
  rules_feat: "feats",
  rules_npc: "creating_npcs",
  rules_skill: "using_skills",
  rules_trait: "traits",
  how_combat_works: "combat",
  actions_in_combat: "actions_in_combat",
  combat_modifiers: "combat_modifiers",
  combat_statistics: "combat_statistics",
  injury_and_death: "injury_and_death",
  movement_and_distance: "movement_position_and_distance",
  movement: "movement",
  special_initiative_actions: "special_initiative_actions",
  special_attacks: "special_attacks",
  special_abilities: "special_abilities",
  big_and_little_creatures: "big_and_little_creatures_in_combat",
  character_create: "generating_a_character",
  rules_character_advancement: "character_advancement",
  vital_statistics: "vital_statistics",
  wealth_and_money: "wealth_and_money",
  special_materials: "special_materials",
  environmental_rules: "environment",
  environment_hazards: "hazards",
  the_planes: "the_planes",
  building_adventure: "designing_encounters",
  starting_campaign: "gamemastering",
  ending_campaign: "gamemastering",
  preparing_game: "gamemastering",
  during_game: "gamemastering",
  campaign_tips: "gamemastering",
  rules_spell_arcane_spells: "arcane_spells",
  rules_spell_divine_spells: "divine_spells",
  rules_spell_casting_spells: "casting_spells",
  rules_spell_spell_descriptions: "spell_descriptions",
  rules_spell_schools: "school",
  rules_spell_special_abilities: "special_abilities",
  rules_spell_description: "magic",
  rules_mythic_spells: "mythic_spells",
  rules_mythic_description: "mythic_game",
  rules_duels: "duels",
  variant_rules_called_shots: "called_shots",
  variant_rules_armor_as_damage_reduction: "armor_as_damage_reduction",
  bestiary_appendix_universal_monster_rules: "universal_monster_rules",
  bestiary_appendix_monster_creation: "monster_creation",
  bestiary_appendix_monster_roles: "monster_roles",
  bestiary_appendix_creature_types: "creature_types",
  bestiary_appendix_encounter_tables: "encounter_tables",
  bestiary_appendix_monsters_as_pcs: "monster_as_pcs",
  bestiary_appendix_simple_template: "simple_templates",
  bestiary_appendix_acquired_template: "acquired_templates",
  bestiary_appendix_inherited_template: "inherited_templates",
  bestiary_appendix_adding_racial_hit_dice: "adding_racial_hit_dice",
  haunts_description: "haunts",
  traps_description: "traps",
  armors_description: "armor",
  weapons_description: "weapons",
};

let cachedRules: DbRuleEntry[] | null = null;

export function getDbRules(): DbRuleEntry[] {
  if (cachedRules) return cachedRules;
  const out: DbRuleEntry[] = [];
  const subIndex = new Map<string, { title: string; body: string }>();
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const hasSec = db
          .prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sections'")
          .get();
        if (!hasSec) continue;

        const rootList = db
          .prepare(
            `SELECT section_id, lft, rgt FROM sections
             WHERE LOWER(TRIM(type)) = 'list' AND LOWER(TRIM(name)) = 'rules'
             ORDER BY lft ASC LIMIT 1`
          )
          .get() as { section_id: number; lft: number; rgt: number } | undefined;
        if (!rootList) continue;

        const subStmt = db.prepare(
          `SELECT name, body FROM sections
           WHERE lft > ? AND rgt < ? AND COALESCE(TRIM(name), '') <> ''
           ORDER BY lft ASC`
        );

        const allNodes = db
          .prepare(
            `SELECT section_id, parent_id, lft, rgt, type, name, source, body
             FROM sections
             WHERE lft > ? AND rgt < ? AND COALESCE(TRIM(name), '') <> ''
             ORDER BY lft ASC`
          )
          .all(rootList.lft, rootList.rgt) as Array<{
            section_id: number;
            parent_id: number | null;
            lft: number;
            rgt: number;
            type: string;
            name: string;
            source: string | null;
            body: string | null;
          }>;

        for (const node of allNodes) {
          const book = normalizeBookSlug(node.source || fallbackBook);
          const slug = toSlug(node.name);
          const parts: string[] = [];
          if (node.body && node.body.trim()) parts.push(node.body.trim());
          const subs = subStmt.all(node.lft, node.rgt) as Array<{
            name: string;
            body: string | null;
          }>;
          for (const sb of subs) {
            if (sb.body && sb.body.trim()) {
              parts.push(`<h3>${sb.name}</h3>\n${sb.body.trim()}`);
            }
          }
          const combinedBody = parts.join("\n");
          const bookKey = `${book}/${slug}`;
          if (!subIndex.has(bookKey) && combinedBody) {
            subIndex.set(bookKey, { title: node.name, body: combinedBody });
          }
          if (!subIndex.has(`*/${slug}`) && combinedBody) {
            subIndex.set(`*/${slug}`, { title: node.name, body: combinedBody });
          }

          if (node.parent_id === rootList.section_id) {
            out.push({
              lang: "ENG",
              book,
              slug,
              title: node.name,
              engName: node.name,
              translator: "",
              body: combinedBody,
              engBody: combinedBody,
            });
          }


        }
      } finally {
        db.close();
      }
    }
  }

  for (const ru of getDbEntriesByCategory("rules")) {
    if (ru.lang !== "RU") continue;
    const aliasSlug = RULE_SLUG_ALIASES[ru.slug] || ru.slug;
    const parts = ru.slug.split("_");
    const tailSlug = parts.length > 2 ? parts.slice(-2).join("_") : ru.slug;
    const peer =
      subIndex.get(`${ru.book}/${aliasSlug}`) ||
      subIndex.get(`${ru.book}/${ru.slug}`) ||
      subIndex.get(`${ru.book}/${tailSlug}`) ||
      subIndex.get(`*/${aliasSlug}`) ||
      subIndex.get(`*/${ru.slug}`);

    out.push({
      lang: "RU",
      book: ru.book,
      slug: ru.slug,
      title: ru.title,
      engName: ru.engName || peer?.title || "",
      translator: ru.translator || "",
      body: ru.body || "",
      engBody: peer?.body || "",
    });
    if (peer) {
      out.push({
        lang: "ENG",
        book: ru.book,
        slug: ru.slug,
        title: peer.title,
        engName: peer.title,
        translator: ru.translator || "",
        body: peer.body,
        engBody: peer.body,
        ruBody: ru.body || "",
      });
    }
  }

  const ruByKey = new Map<string, DbRuleEntry>();
  for (const r of out) {
    if (r.lang !== "RU" || !r.body.trim()) continue;
    ruByKey.set(`${r.book}/${r.slug}`, r);
    const alias = RULE_SLUG_ALIASES[r.slug];
    if (alias) {
      ruByKey.set(`${r.book}/${alias}`, r);
      ruByKey.set(`*/${alias}`, r);
    }
    ruByKey.set(`*/${r.slug}`, r);
  }
  for (const e of out) {
    if (e.lang === "ENG" && (!e.ruBody || !e.ruBody.trim())) {
      const hit =
        ruByKey.get(`${e.book}/${e.slug}`) ||
        ruByKey.get(`*/${e.slug}`);
      if (hit) {
        e.ruBody = hit.body;
        if (!e.translator && hit.translator) e.translator = hit.translator;
      }
    }
  }

  cachedRules = out;
  return out;
}

export interface DbAbilityEntry {
  lang: string;
  book: string;
  slug: string;
  title: string;
  engName: string;
  subtype: string;
  abilityType: string;
  parentName: string;
  translator: string;
  body: string;
}

let cachedAbilities: DbAbilityEntry[] | null = null;

export function getDbAbilities(): DbAbilityEntry[] {
  if (cachedAbilities) return cachedAbilities;
  const out: DbAbilityEntry[] = [];
  const psrdDir = path.join(DATA_DIR, "psrd");

  if (fs.existsSync(psrdDir)) {
    const files = fs
      .readdirSync(psrdDir)
      .filter((f) => /^book-.*\.db$/i.test(f))
      .sort();

    for (const file of files) {
      const fallbackBook = normalizeBookSlug(file);
      const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
      try {
        const hasSec = db
          .prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sections'")
          .get();
        if (!hasSec) continue;

        const rows = db
          .prepare(
            `SELECT
               a.section_id, a.lft, a.rgt, a.subtype, a.name, a.source,
               a.description, a.body,
               p.type AS p_type, p.name AS p_name,
               gp.type AS gp_type, gp.name AS gp_name,
               ggp.type AS ggp_type, ggp.name AS ggp_name,
               gggp.type AS gggp_type, gggp.name AS gggp_name
             FROM sections a
             LEFT JOIN sections p ON p.section_id = a.parent_id
             LEFT JOIN sections gp ON gp.section_id = p.parent_id
             LEFT JOIN sections ggp ON ggp.section_id = gp.parent_id
             LEFT JOIN sections gggp ON gggp.section_id = ggp.parent_id
             WHERE (
               LOWER(TRIM(a.type)) = 'ability'
               OR (
                 LOWER(TRIM(a.type)) = 'section'
                 AND LOWER(TRIM(COALESCE(a.subtype, ''))) IN (
                   'alchemist_discovery', 'ninja_trick', 'rogue_talent',
                   'rogue_advanced_talent', 'barbarian_rage_power',
                   'arcanist_exploit', 'arcanist_greater_exploit',
                   'magus_arcana', 'witch_hex', 'witch_major_hex',
                   'witch_grand_hex', 'shaman_hex', 'gunslinger_deed',
                   'swashbuckler_deed', 'investigator_talent',
                   'slayer_talent', 'slayer_advanced_talent'
                 )
               )
             )
               AND COALESCE(TRIM(a.name), '') <> ''
             ORDER BY a.lft ASC`
          )
          .all() as Array<Record<string, any>>;

        const childStmt = db.prepare(
          `SELECT name, body FROM sections
           WHERE lft > ? AND rgt < ? AND COALESCE(TRIM(name), '') <> ''
           ORDER BY lft ASC`
        );

        for (const r of rows) {
          const book = normalizeBookSlug(String(r.source || fallbackBook));
          const sub = String(r.subtype || "").trim();
          const baseSlug = toSlug(String(r.name));
          const slug =
            sub && out.some((e) => e.lang === "ENG" && e.book === book && e.slug === baseSlug)
              ? toSlug(`${sub}_${r.name}`)
              : baseSlug;
          const parts: string[] = [];
          if (r.description && String(r.description).trim()) {
            parts.push(`<p>${String(r.description).trim()}</p>`);
          }
          if (r.body && String(r.body).trim()) {
            parts.push(String(r.body).trim());
          }
          const kids = childStmt.all(r.lft, r.rgt) as Array<{
            name: string;
            body: string | null;
          }>;
          for (const k of kids) {
            if (k.body && k.body.trim()) {
              parts.push(`<h4>${k.name}</h4>\n${k.body.trim()}`);
            }
          }
          out.push({
            lang: "ENG",
            book,
            slug,
            title: String(r.name).trim(),
            engName: String(r.name).trim(),
            subtype: sub,
            abilityType: String((r as any).ability_type || '').trim(),
            parentName: (() => {
              const chain = [
                [r.p_type, r.p_name],
                [r.gp_type, r.gp_name],
                [r.ggp_type, r.ggp_name],
                [r.gggp_type, r.gggp_name],
              ]
                .map(([t, n]) => [String(t || "").trim().toLowerCase(), String(n || "").trim()])
                .filter(([, n]) => Boolean(n));
              const anc = db
                .prepare(
                  `SELECT name FROM sections
                   WHERE lft < ? AND rgt > ?
                     AND LOWER(TRIM(type)) IN (
                       'class', 'prestige', 'npc', 'class_archetype',
                       'race', 'creature', 'animal_companion'
                     )
                     AND COALESCE(TRIM(name), '') <> ''
                   ORDER BY lft DESC
                   LIMIT 1`
                )
                .get(r.lft, r.rgt) as { name: string } | undefined;
              const owner = anc?.name?.trim() || chain.find(([t]) =>
                ["class", "prestige", "npc", "class_archetype", "race", "creature", "animal_companion"].includes(t)
              )?.[1];
              const section = chain[0]?.[1];
              return Array.from(new Set([owner, section].filter(Boolean))).join(" — ");
            })(),
            translator: "",
            body: parts.join("\n"),
          });
        }
      } finally {
        db.close();
      }
    }
  }

  for (const ru of getDbEntriesByCategory("ability")) {
    if (ru.lang !== "RU") continue;
    const engPeer = out.find(
      (e) => e.lang === "ENG" && e.book === ru.book && e.slug === ru.slug
    );
    out.push({
      lang: "RU",
      book: ru.book,
      slug: ru.slug,
      title: ru.title,
      engName: ru.engName || engPeer?.engName || "",
      subtype: String((ru as any).subtype || engPeer?.subtype || ""),
      abilityType: String((ru as any).ability_type || engPeer?.abilityType || ""),
      parentName: engPeer?.parentName || "",
      translator: ru.translator || "",
      body: ru.body || "",
    });
  }

  cachedAbilities = out;
  return out;
}

let cachedSectionPeers: {
  domain: Map<string, { title: string; body: string }>;
  order: Map<string, { title: string; body: string }>;
} | null = null;

export function getEngDomainOrOrderPeer(
  category: "domain" | "order",
  slug: string
): { title: string; body: string } | null {
  if (!cachedSectionPeers) {
    const domain = new Map<string, { title: string; body: string }>();
    const order = new Map<string, { title: string; body: string }>();
    const psrdDir = path.join(DATA_DIR, "psrd");

    if (fs.existsSync(psrdDir)) {
      const files = fs
        .readdirSync(psrdDir)
        .filter((f) => /^book-.*\.db$/i.test(f))
        .sort();

      for (const file of files) {
        const db = __openCachedRoDb(Database, path.join(psrdDir, file), { readonly: true });
        try {
          const hasSec = db
            .prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sections'")
            .get();
          if (!hasSec) continue;

          const subStmt = db.prepare(
            `SELECT name, body FROM sections
             WHERE lft > ? AND rgt < ? AND COALESCE(TRIM(name), '') <> ''
             ORDER BY lft ASC`
          );

          const domRows = db
            .prepare(
              `SELECT lft, rgt, name, description, body, COALESCE(url, '') AS url FROM sections
               WHERE LOWER(TRIM(type)) = 'section'
                 AND (
                   LOWER(name) LIKE '%domain%'
                   OR LOWER(name) LIKE '%inquisition%'
                   OR LOWER(COALESCE(url, '')) LIKE '%/domains/%'
                   OR LOWER(COALESCE(url, '')) LIKE '%/subdomains/%'
                   OR LOWER(COALESCE(url, '')) LIKE '%/inquisitions/%'
                 )
               ORDER BY lft ASC`
            )
            .all() as Array<Record<string, any>>;

          for (const r of domRows) {
            const rawName = String(r.name || "").trim();
            const key = toSlug(rawName.replace(/\s+(sub?domain|domain)$/i, ""));
            if (!key || domain.has(key)) continue;
            const parts: string[] = [];
            if (r.description && String(r.description).trim()) {
              parts.push(`<p>${String(r.description).trim()}</p>`);
            }
            if (r.body && String(r.body).trim()) parts.push(String(r.body).trim());
            for (const sb of subStmt.all(r.lft, r.rgt) as Array<Record<string, any>>) {
              if (sb.body && String(sb.body).trim()) {
                parts.push(`<h4>${String(sb.name).trim()}</h4>\n${String(sb.body).trim()}`);
              }
            }
            if (parts.length) domain.set(key, { title: rawName, body: parts.join("\n") });
          }

          const ordRows = db
            .prepare(
              `SELECT lft, rgt, name, description, body FROM sections
               WHERE LOWER(TRIM(type)) = 'section'
                 AND (LOWER(name) LIKE 'order of %' OR LOWER(name) LIKE 'ronin%')
               ORDER BY lft ASC`
            )
            .all() as Array<Record<string, any>>;

          for (const r of ordRows) {
            const rawName = String(r.name || "").trim();
            const key = toSlug(rawName.replace(/^order\s+of\s+(the\s+)?/i, ""));
            if (!key || order.has(key)) continue;
            const parts: string[] = [];
            if (r.description && String(r.description).trim()) {
              parts.push(`<p>${String(r.description).trim()}</p>`);
            }
            if (r.body && String(r.body).trim()) parts.push(String(r.body).trim());
            for (const sb of subStmt.all(r.lft, r.rgt) as Array<Record<string, any>>) {
              if (sb.body && String(sb.body).trim()) {
                parts.push(`<h4>${String(sb.name).trim()}</h4>\n${String(sb.body).trim()}`);
              }
            }
            if (parts.length) order.set(key, { title: rawName, body: parts.join("\n") });
          }
        } finally {
          db.close();
        }
      }
    }
    cachedSectionPeers = { domain, order };
  }

  const clean = toSlug(slug);
  const shortKey =
    category === "order"
      ? clean.replace(/^order_of_(the_)?/, "")
      : clean.replace(/_(sub?domain|domain)$/, "");
  const map = cachedSectionPeers[category];
  return (
    map.get(clean) ||
    map.get(shortKey) ||
    (clean === "ronin" ? map.get("ronin_knight_errant") : undefined) ||
    null
  );
}
