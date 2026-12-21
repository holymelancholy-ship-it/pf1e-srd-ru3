import type { APIRoute } from 'astro';
import { getDbAbilities, getDbRules, getDbSearchIndex, getEngDomainOrOrderPeer } from '../lib/psrdDb.ts';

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

export const GET: APIRoute = () => {
  const seenContent = new Set<string>();
  const docs: SearchDoc[] = [];

  const hiddenSections = new Set(['ability', 'mythic_spell', 'resource', 'kingdom_resource', 'army', 'vehicle', 'drawback', 'settlement']);
  for (const raw of getDbSearchIndex()) {
    if (hiddenSections.has(String(raw.c || '').toLowerCase())) continue;
    const t = stripHtml(raw.t);
    let e = stripHtml(raw.e);
    const s = stripHtml(raw.s).slice(0, 120);
    if (!e && (raw.c === 'domain' || raw.c === 'order')) {
      const slug = String(raw.u || '').split('/').filter(Boolean).pop() || '';
      const peer = getEngDomainOrOrderPeer(raw.c, slug);
      if (peer) e = stripHtml(peer.title);
    }

    const contentKey = [
      raw.l.toLowerCase(),
      raw.c.toLowerCase(),
      raw.b.toLowerCase(),
      t.toLowerCase(),
      s.toLowerCase(),
    ].join('::');

    if (seenContent.has(contentKey)) continue;
    seenContent.add(contentKey);

    docs.push({
      t,
      e: e && e !== t ? e : '',
      l: raw.l,
      b: raw.b,
      c: raw.c,
      u: raw.u,
      s,
    });
  }

  for (const rule of getDbRules()) {
    const t = stripHtml(rule.title);
    const e = stripHtml(rule.engName);
    const s = stripHtml(rule.body).slice(0, 120);
    const contentKey = [
      rule.lang.toLowerCase(),
      'rules',
      rule.book.toLowerCase(),
      t.toLowerCase(),
      s.toLowerCase(),
    ].join('::');
    if (seenContent.has(contentKey)) continue;
    seenContent.add(contentKey);
    docs.push({
      t,
      e: e && e !== t ? e : '',
      l: rule.lang,
      b: rule.book,
      c: 'rules',
      u: `/${rule.lang}/${rule.book}/rules/${rule.slug}`,
      s,
    });
  }

  const ownerCats = new Set([
    'class', 'prestige', 'npc', 'class_archetype',
    'race', 'creature', 'animal_companion',
  ]);
  const ownerByKey = new Map<string, { u: string; c: string }>();
  for (const d of docs) {
    if (ownerCats.has(d.c)) {
      const ref = { u: d.u, c: d.c };
      ownerByKey.set(`${d.l.toLowerCase()}::${d.t.toLowerCase()}`, ref);
      if (d.e) ownerByKey.set(`${d.l.toLowerCase()}::${d.e.toLowerCase()}`, ref);
    }
  }
  for (const ab of getDbAbilities()) {
    const ownerName = String(ab.parentName || '').split(/\s+[\u2014-]\s+/)[0].trim().toLowerCase();
    const target = ownerByKey.get(`${ab.lang.toLowerCase()}::${ownerName}`) || ownerByKey.get(`eng::${ownerName}`);
    if (!target) continue;
    const t = stripHtml(ab.title);
    const e = stripHtml(ab.engName);
    const s = stripHtml(ab.body).slice(0, 120);
    const k = [ab.lang.toLowerCase(), 'ability_ref', t.toLowerCase(), target.u].join('::');
    if (seenContent.has(k)) continue;
    seenContent.add(k);
    docs.push({
      t,
      e: e && e !== t ? e : '',
      l: ab.lang,
      b: ab.book,
      c: target.c,
      u: target.u,
      s,
    });
  }

  const PAREN_ABILITY_RX = /<(?:b|strong|span\s+class="textHeader")>\s*([^<(]{2,80}?)\s*\(([A-Za-z][A-Za-z0-9'?:\/,\- ]{2,70})\)/gi;
  for (const raw of getDbSearchIndex()) {
    const cat = String(raw.c || '').toLowerCase();
    if (!ownerCats.has(cat)) continue;
    const html = String((raw as any).body || raw.s || '');
    for (const m of html.matchAll(PAREN_ABILITY_RX)) {
      const ruName = stripHtml(m[1]).replace(/[:;-]+$/, '').trim();
      const enName = stripHtml(m[2]).replace(/[:;-]+$/, '').trim();
      if (!ruName || !enName) continue;
      const k = [String(raw.l).toLowerCase(), 'inline_ab', enName.toLowerCase(), raw.u].join('::');
      if (seenContent.has(k)) continue;
      seenContent.add(k);
      docs.push({
        t: ruName,
        e: enName,
        l: raw.l,
        b: raw.b,
        c: raw.c,
        u: raw.u,
        s: `${stripHtml(raw.t)} ? ${stripHtml(raw.s).slice(0, 90)}`,
      });
    }
  }

  return new Response(JSON.stringify(docs), {
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
};
