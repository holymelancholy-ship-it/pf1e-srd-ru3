import { ENTITY_SCHEMAS } from './src/lib/entitySchemas.ts';
import { defineConfig } from 'astro/config';
import Database from 'better-sqlite3';
import path from 'node:path';

const DETAIL_TABLES = {
  creature: {
    table: 'ru_creature_details',
    cols: [
      'cr', 'xp', 'alignment', 'size', 'creature_type', 'creature_subtype',
      'init', 'senses', 'aura', 'ac', 'hp', 'fortitude', 'reflex', 'will',
      'defensive_abilities', 'dr', 'resist', 'immune', 'sr', 'weaknesses',
      'speed', 'melee', 'ranged', 'space', 'reach', 'special_attacks',
      'strength', 'dexterity', 'constitution', 'intelligence', 'wisdom',
      'charisma', 'base_attack', 'cmb', 'cmd', 'feats', 'skills',
      'racial_modifiers', 'languages', 'special_qualities', 'gear',
      'combat_gear', 'other_gear', 'environment', 'organization', 'treasure',
    ],
  },
  item: {
    table: 'ru_item_details',
    cols: [
      'aura',
      'slot',
      'cl',
      'price',
      'weight',
      'requirements',
      'skill',
      'cr_increase',
      'cost',
    ],
  },
  affliction: {
    table: 'ru_affliction_details',
    cols: [
      'contracted',
      'save',
      'onset',
      'frequency',
      'effect',
      'initial_effect',
      'secondary_effect',
      'cure',
    ],
  },
  domain: {
    table: 'ru_domain_details',
    cols: ['deities', 'associated_subdomains', 'associated_domains', 'replacement_power', 'replacement_spells'],
  },
  inquisition: {
    table: 'ru_domain_details',
    cols: ['deities'],
  },
  subdomain: {
    table: ENTITY_SCHEMAS.subdomain.detailsTable,
    cols: ENTITY_SCHEMAS.subdomain.fields.map((f) => f.key),
  },
  class: {
    table: ENTITY_SCHEMAS.class.detailsTable,
    cols: ENTITY_SCHEMAS.class.fields.map((f) => f.key),
  },
  prestige: {
    table: ENTITY_SCHEMAS.class.detailsTable,
    cols: ENTITY_SCHEMAS.class.fields.map((f) => f.key),
  },
  npc: {
    table: ENTITY_SCHEMAS.class.detailsTable,
    cols: ENTITY_SCHEMAS.class.fields.map((f) => f.key),
  },
  animal_companion: {
    table: ENTITY_SCHEMAS.animal_companion.detailsTable,
    cols: ENTITY_SCHEMAS.animal_companion.fields.map((f) => f.key),
  },
  spell: {
    table: 'ru_spell_details',
    cols: [
      'school',
      'subschool_text',
      'descriptor_text',
      'level_text',
      'component_text',
      'casting_time',
      'range',
      'duration',
      'saving_throw',
      'spell_resistance',
    ],
  },
};

function tableExists(db, name) {
  return Boolean(
    db
      .prepare("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?")
      .get(name)
  );
}

function detectCategory(row) {
  const t = String(row.type || '').trim().toLowerCase();
  const s = String(row.subtype || '').trim().toLowerCase();
  if (t === 'class' && (s === 'prestige' || s === 'npc')) return s;
  return t;
}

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
                ? db
                    .prepare('SELECT * FROM ru_sections WHERE source_key = ?')
                    .get(key)
                : null;
              if (!row && cat && slug) {
                const candidates = db
                  .prepare(
                    "SELECT * FROM ru_sections WHERE (parent_id IS NULL OR (LOWER(TRIM(COALESCE(type, ''))) = 'domain' AND LOWER(TRIM(COALESCE(subtype, ''))) = 'subdomain')) AND COALESCE(TRIM(name), '') <> ''"
                  )
                  .all();
                row =
                  candidates.find(
                    (r) =>
                      detectCategory(r) === cat &&
                      (toSlug(r.url) === slug ||
                        toSlug(r.name) === slug ||
                        toSlug(r.source_key) === slug)
                  ) || null;
              }
              if (!row) return send(res, 200, { row: null });

              const entityType = detectCategory(row);
              const details = {};
              const spec = DETAIL_TABLES[entityType];
              if (spec && tableExists(db, spec.table)) {
                const dRow = db
                  .prepare(`SELECT * FROM ${spec.table} WHERE section_id = ?`)
                  .get(row.section_id);
                if (dRow) {
                  for (const col of spec.cols) {
                    details[col] = dRow[col] ?? '';
                  }
                }
              }

              const children = db
                .prepare(
                  `SELECT section_id, subtype, name, COALESCE(source, '') AS source, body,
                          COALESCE((SELECT t.name_en FROM translations t WHERE t.source_key = ru_sections.source_key LIMIT 1), '') AS name_en
                   FROM ru_sections
                   WHERE parent_id = ?
                     AND LOWER(TRIM(COALESCE(type, ''))) <> 'domain'
                   ORDER BY lft ASC, section_id ASC`
                )
                .all(row.section_id)
                .map((ch) => {
                  const chDetails = {};
                  if (spec && tableExists(db, spec.table)) {
                    const cd = db
                      .prepare(`SELECT * FROM ${spec.table} WHERE section_id = ?`)
                      .get(ch.section_id);
                    if (cd) {
                      for (const col of spec.cols) {
                        chDetails[col] = cd[col] ?? '';
                      }
                    }
                  }
                  return {
                    subtype: ch.subtype || 'feature',
                    name: ch.name || '',
                    source: ch.source || '',
                    name_en: ch.name_en || '',
                    body: ch.body || '',
                    details: chDetails,
                  };
                });

              return send(res, 200, {
                row: {
                  source_key: row.source_key,
                  entity_type: entityType,
                  subtype: row.subtype || '',
                  source_book: row.source || 'other',
                  alias: row.url || slug,
                  name_ru: row.name || '',
                  description: row.description || '',
                  body: row.body || '',
                  translator: row.translator || '',
                  details,
                  children,
                },
              });
            } finally {
              db.close();
            }
          }
          if (req.method === 'POST' || req.method === 'PUT') {
            const chunks = [];
            for await (const ch of req) chunks.push(ch);
            const payload = JSON.parse(
              Buffer.concat(chunks).toString('utf-8') || '{}'
            );

            const category = toSlug(payload.entity_type || 'feat', 'feat');
            const dbType =
              category === 'prestige' || category === 'npc' ? 'class' : category;
            const dbSubtype =
              category === 'prestige' || category === 'npc'
                ? category
                : String(
                    payload.subtype || (dbType === 'class' ? 'base' : '')
                  ).trim();
            const book = toSlug(payload.source_book || 'other', 'other');
            const alias = toSlug(payload.alias || payload.name_ru || 'entry');
            const sourceKey =
              String(payload.source_key || '').trim() ||
              `custom://${category}/${alias}`;
            const kids = Array.isArray(payload.children)
              ? payload.children.filter(
                  (k) =>
                    String(k?.name || '').trim() ||
                    String(k?.body || '').trim() ||
                    (k?.details &&
                      Object.values(k.details).some((v) => String(v || '').trim()))
                )
              : [];
            const rgt = 2 + kids.length * 2;
            const translator = String(payload.translator || '').trim();

            const db = new Database(dbPath);
            try {
              const saveTx = db.transaction(() => {
                db.prepare(
                  `INSERT INTO ru_sections
                     (type, subtype, lft, rgt, parent_id, name, source, description, body, url, source_key, translator, status)
                   VALUES (?, ?, 1, ?, NULL, ?, ?, ?, ?, ?, ?, ?, 'verified')
                   ON CONFLICT(source_key) DO UPDATE SET
                     type = excluded.type,
                     subtype = excluded.subtype,
                     lft = 1,
                     rgt = excluded.rgt,
                     parent_id = NULL,
                     name = excluded.name,
                     source = excluded.source,
                     description = excluded.description,
                     body = excluded.body,
                     url = excluded.url,
                     translator = excluded.translator,
                     status = 'verified'`
                ).run(
                  dbType,
                  dbSubtype,
                  rgt,
                  String(payload.name_ru || '').trim(),
                  book,
                  String(payload.description || '').trim(),
                  String(payload.body || '').trim(),
                  alias,
                  sourceKey,
                  translator
                );

                const parentId = db
                  .prepare(
                    'SELECT section_id FROM ru_sections WHERE source_key = ?'
                  )
                  .get(sourceKey).section_id;

                const spec = DETAIL_TABLES[category];
                const detailsObj =
                  payload.details && typeof payload.details === 'object'
                    ? payload.details
                    : {};
                if (spec && tableExists(db, spec.table)) {
                  const placeholders = spec.cols.map(() => '?').join(', ');
                  const updates = spec.cols
                    .map((c) => `${c} = excluded.${c}`)
                    .join(', ');
                  const vals = spec.cols.map((c) =>
                    String(detailsObj[c] ?? '').trim()
                  );
                  db.prepare(
                    `INSERT INTO ${spec.table} (section_id, ${spec.cols.join(', ')})
                     VALUES (?, ${placeholders})
                     ON CONFLICT(section_id) DO UPDATE SET ${updates}`
                  ).run(parentId, ...vals);
                }

                db.prepare("DELETE FROM ru_sections WHERE parent_id = ? AND LOWER(TRIM(COALESCE(type, ''))) <> 'domain'").run(
                  parentId
                );
                kids.forEach((ch, idx) => {
                  const n = idx + 1;
                  const chLft = n * 2;
                  const chRgt = chLft + 1;
                  const chSub = String(ch.subtype || 'feature').trim();
                  const chKey = `${sourceKey}#sec_${n}`;
                  db.prepare(
                    `INSERT INTO ru_sections
                       (type, subtype, lft, rgt, parent_id, name, source, description, body, url, source_key, translator, status)
                     VALUES ('section', ?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?, 'verified')`
                  ).run(
                    chSub,
                    chLft,
                    chRgt,
                    parentId,
                    String(ch.name || '').trim(),
                    String(ch.source || '').trim() || book,
                    String(ch.body || '').trim(),
                    `${alias}_s${n}`,
                    chKey,
                    translator
                  );

                  const chId = db
                    .prepare(
                      'SELECT section_id FROM ru_sections WHERE source_key = ?'
                    )
                    .get(chKey).section_id;
                  const chNameEn = String(ch.name_en || '').trim();
                  if (chNameEn) {
                    db.prepare(
                      `INSERT INTO translations (source_key, name_en, name_ru)
                       VALUES (?, ?, ?)
                       ON CONFLICT(source_key) DO UPDATE SET
                         name_en = excluded.name_en,
                         name_ru = excluded.name_ru`
                    ).run(chKey, chNameEn, String(ch.name || '').trim());
                  }

                  if (
                    spec &&
                    tableExists(db, spec.table) &&
                    ch.details &&
                    typeof ch.details === 'object'
                  ) {
                    const ph = spec.cols.map(() => '?').join(', ');
                    const upd = spec.cols
                      .map((c) => `${c} = excluded.${c}`)
                      .join(', ');
                    const chVals = spec.cols.map((c) =>
                      String(ch.details[c] ?? '').trim()
                    );
                    db.prepare(
                      `INSERT INTO ${spec.table} (section_id, ${spec.cols.join(', ')})
                       VALUES (?, ${ph})
                       ON CONFLICT(section_id) DO UPDATE SET ${upd}`
                    ).run(chId, ...chVals);
                  }
                });
              });
              saveTx();
            } finally {
              db.close();
            }

            setTimeout(() => {
              server.restart().catch(() => {});
            }, 50);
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
