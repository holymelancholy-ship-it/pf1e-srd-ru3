import type { APIRoute } from 'astro';
import { getCollection } from 'astro:content';
import {
  detectClassOrCreatureBucket,
  getBucketSlug,
} from '../lib/entryBuckets.ts';

const SEARCH_COLLECTIONS = [
  'class',
  'spell',
  'feat',
  'affliction',
  'animal_companion',
  'trait',
  'racial_trait',
  'skill',
  'class_archetype',
  'creature',
  'drawback',
  'haunt',
  'item',
  'mythic_spell',
  'race',
  'rules',
  'settlement',
  'trap',
  'vehicle',
] as const;

const stripHtml = (raw: unknown): string =>
  String(raw ?? '')
    .replace(/<[^>]+>/g, ' ')
    .replace(/&[a-z#0-9]+;/gi, ' ')
    .replace(/\s+/g, ' ')
    .trim();

type SearchDoc = {
  t: string;
  e: string;
  l: string;
  b: string;
  c: string;
  u: string;
  s: string;
  p?: string;
};

function collectAllNames(
  node: unknown,
  parentTitle: string,
  meta: { lang: string; book: string; col: string; url: string },
  seenNames: Set<string>,
  pushDoc: (doc: SearchDoc) => void
) {
  if (!node || typeof node !== 'object') return;
  if (Array.isArray(node)) {
    for (const item of node) {
      collectAllNames(item, parentTitle, meta, seenNames, pushDoc);
    }
    return;
  }
  const obj = node as Record<string, unknown>;
  const rawName = stripHtml(obj.name_ru || obj.name);
  const rawEng = stripHtml(obj.engName);
  const checkKey = (rawEng || rawName).toLowerCase();

  if (rawName && checkKey) {
    const dedupeKey = `${meta.url.toLowerCase()}::${checkKey}`;
    if (!seenNames.has(dedupeKey)) {
      seenNames.add(dedupeKey);
      const snippet = stripHtml(
        obj.description_ru || obj.description || obj.body_ru || obj.body
      ).slice(0, 120);
      pushDoc({
        t: rawName,
        e: rawEng && rawEng !== rawName ? rawEng : '',
        l: meta.lang,
        b: meta.book,
        c: meta.col,
        u: meta.url,
        s: snippet,
        p: parentTitle,
      });
    }
  }

  for (const [key, value] of Object.entries(obj)) {
    if (key === 'name' || key === 'name_ru' || key === 'engName') continue;
    if (value && typeof value === 'object') {
      collectAllNames(value, parentTitle, meta, seenNames, pushDoc);
    }
  }
}
export const GET: APIRoute = async () => {
  const seenUrls = new Set<string>();
  const seenNames = new Set<string>();
  const seenContent = new Set<string>();
  const docs: SearchDoc[] = [];

  const pushDoc = (doc: SearchDoc) => {
    const contentKey = [
      doc.l.toLowerCase(),
      doc.c.toLowerCase(),
      doc.b.toLowerCase(),
      doc.t.toLowerCase(),
      doc.s.toLowerCase(),
    ].join('::');
    if (seenContent.has(contentKey)) return;
    seenContent.add(contentKey);
    docs.push(doc);
  };

  for (const col of SEARCH_COLLECTIONS) {
    const entries = await getCollection(col);
    for (const entry of entries) {
      const parts = entry.id.replace(/\\/g, '/').replace(/^\/+/, '').split('/').filter(Boolean);
      const catIdx = parts.findIndex((p) => p.toLowerCase() === col);
      if (catIdx < 2) continue;

      const lang = parts[0];
      const book = parts[1];
      const tail = parts.slice(catIdx + 1);
      if (!lang || !book || tail.length === 0) continue;

      const d = entry.data as Record<string, any>;
      const bucket =
        col === 'class' || col === 'creature'
          ? detectClassOrCreatureBucket({ id: entry.id, data: d }) || col
          : col;

      const slug =
        bucket === 'class' ||
        bucket === 'prestige' ||
        bucket === 'creature' ||
        bucket === 'npc'
          ? getBucketSlug({ id: entry.id, data: d }, bucket)
          : col === 'animal_companion'
            ? tail[tail.length - 1]
            : tail.join('/');
      if (!slug) continue;

      const url = `/${lang}/${book}/${bucket}/${slug}`;
      const urlKey = url.toLowerCase();
      if (seenUrls.has(urlKey)) continue;
      seenUrls.add(urlKey);

      const title = stripHtml(d.name_ru || d.name || slug);
      const eng = stripHtml(d.engName);
      const snippet = stripHtml(
        d.description_ru || d.description || d.body_ru || d.body
      ).slice(0, 120);

      seenNames.add(`${urlKey}::${(eng || title).toLowerCase()}`);
      pushDoc({
        t: title,
        e: eng && eng !== title ? eng : '',
        l: lang,
        b: book,
        c: bucket,
        u: url,
        s: snippet,
      });

      for (const [key, value] of Object.entries(d)) {
        if (key === 'name' || key === 'name_ru' || key === 'engName') continue;
        if (value && typeof value === 'object') {
          collectAllNames(value, title, { lang, book, col: bucket, url }, seenNames, pushDoc);
        }
      }
    }
  }

  return new Response(JSON.stringify(docs), {
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
};
