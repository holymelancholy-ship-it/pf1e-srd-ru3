import type { APIRoute } from 'astro';
import { getDbRules, getDbSearchIndex, getEngDomainOrOrderPeer } from '../lib/psrdDb.ts';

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

  return new Response(JSON.stringify(docs), {
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
};
