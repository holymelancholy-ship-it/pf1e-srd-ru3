import type { APIRoute } from 'astro';
import { getDbSearchIndex } from '../lib/psrdDb.ts';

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

  for (const raw of getDbSearchIndex()) {
    const t = stripHtml(raw.t);
    const e = stripHtml(raw.e);
    const s = stripHtml(raw.s).slice(0, 120);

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

  return new Response(JSON.stringify(docs), {
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
};
