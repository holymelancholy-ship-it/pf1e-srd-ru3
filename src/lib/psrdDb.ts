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
    const db = new Database(path.join(psrdDir, file), { readonly: true });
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
    const db = new Database(translationsPath, { readonly: true });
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
             WHERE parent_id IS NULL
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

  return { hasRu, hasEng, items };
}

export function getDbSearchIndex(): SearchIndexDoc[] {
  const docs: SearchIndexDoc[] = [];

  const translationsPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(translationsPath)) {
    const db = new Database(translationsPath, { readonly: true });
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
             WHERE parent_id IS NULL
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

  return docs;
}

export function getDbEntriesByCategory(category: string): DbPageEntry[] {
  const target = normalizeSection(category);
  if (!target) return [];

  const result: DbPageEntry[] = [];
  const translationsPath = path.join(DATA_DIR, "translations.db");
  if (fs.existsSync(translationsPath)) {
    const db = new Database(translationsPath, { readonly: true });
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
             WHERE parent_id IS NULL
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
      const db = new Database(path.join(psrdDir, file), { readonly: true });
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
    const tdb = new Database(tPath, { readonly: true });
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
               AND s.parent_id IS NULL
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
      const db = new Database(path.join(psrdDir, file), { readonly: true });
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
    const db = new Database(translationsPath, { readonly: true });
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
      const db = new Database(path.join(psrdDir, file), { readonly: true });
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
      const db = new Database(path.join(psrdDir, file), { readonly: true });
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
      const db = new Database(path.join(psrdDir, file), { readonly: true });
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
    const tdb = new Database(tPath, { readonly: true });
    try {
      const rows = tdb
        .prepare(
          `SELECT url, name, subtype
           FROM ru_sections
           WHERE type = 'class_archetype'
             AND parent_id IS NULL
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
      const db = new Database(path.join(psrdDir, file), { readonly: true });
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

  for (const ru of getDbEntriesByCategory("creature")) {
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
      data: {
        ...(engPeer?.data ?? {}),
        name: ru.title,
        name_ru: ru.title,
        engName: ru.engName || engPeer?.engName || "",
        body_ru: ru.body,
        translator: ru.translator || "",
      },
    });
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
      const db = new Database(path.join(psrdDir, file), { readonly: true });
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
    const tdb = new Database(tPath, { readonly: true });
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
               AND s.parent_id IS NULL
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
      const db = new Database(path.join(psrdDir, file), { readonly: true });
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
      const db = new Database(path.join(psrdDir, file), { readonly: true });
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
      const db = new Database(path.join(psrdDir, file), { readonly: true });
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
    const tdb = new Database(tPath, { readonly: true });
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
               AND s.parent_id IS NULL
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
      const db = new Database(path.join(psrdDir, file), { readonly: true });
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
    const tdb = new Database(tPath, { readonly: true });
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
               AND s.parent_id IS NULL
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
      const db = new Database(path.join(psrdDir, file), { readonly: true });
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
    const tdb = new Database(tPath, { readonly: true });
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
               AND parent_id IS NULL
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
      const db = new Database(path.join(psrdDir, file), { readonly: true });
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
    const tdb = new Database(tPath, { readonly: true });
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
               AND s.parent_id IS NULL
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
