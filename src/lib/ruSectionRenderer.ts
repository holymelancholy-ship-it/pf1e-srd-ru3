import { getReadonlyDb as __getCachedRoDb, getBooksMap as __getCachedBooksMap } from './srdBuildCache.ts';
import fs from 'node:fs';
import path from 'node:path';
import { rewriteLegacyEntityLinks } from './entityLinks.ts';

export interface RuSectionChildRow {
  name?: string | null;
  body?: string | null;
  subtype?: string | null;
  depth?: number | null;
}

export const CLASS_H5_INLINE_STYLE =
  ' style="display:block !important;text-indent:1.5em !important;margin-left:1.10rem !important;margin-right:0 !important;padding-left:1.10rem !important;padding-right:0 !important;width:calc(100% - 1.10rem) !important;max-width:calc(100% - 1.10rem) !important;box-sizing:border-box !important;"';

export function splitTitleAndBookSup(
  rawTitle: string,
  db?: any,
  booksMap?: Record<string, any> | null
): { baseTitle: string; bookSup: string } {
  const title = String(rawTitle || '').trim();
  let baseTitle = title.replace(/<[^>]+>/g, '').trim();
  let bookSup = '';

  const existingSup = title.match(/<sup\b[^>]*>([\s\S]*?)<\/sup>/i);
  if (existingSup && existingSup[1].trim()) {
    baseTitle = title.replace(/<sup\b[^>]*>[\s\S]*?<\/sup>/gi, '').replace(/<[^>]+>/g, '').trim();
    bookSup = `<sup>${existingSup[1].replace(/<[^>]+>/g, '').trim()}</sup>`;
    return { baseTitle, bookSup };
  }

  const abbrM = baseTitle.match(
    /^([\s\S]*?[A-Za-z\u0410-\u042f\u0430-\u044f\u0401\u0451)])(\*?)\s*([A-Z][A-Z0-9]{1,5})$/
  );
  if (abbrM && abbrM[1].trim()) {
    baseTitle = `${abbrM[1].trim()}${abbrM[2]}`;
    bookSup = `<sup>${abbrM[3]}</sup>`;
    return { baseTitle, bookSup };
  }

  if (baseTitle && db && typeof db.prepare === 'function') {
    const cleanLookup = baseTitle
      .replace(/\*+$/, '')
      .replace(/\s*\([^)]*\)\s*$/, '')
      .trim()
      .toLowerCase();
    const abRow = db
      .prepare(
        `SELECT COALESCE(source, '') AS source
         FROM ru_sections
         WHERE LOWER(TRIM(COALESCE(type, ''))) IN ('ability', 'section')
           AND COALESCE(TRIM(source), '') <> ''
           AND (LOWER(TRIM(COALESCE(name, ''))) = ?
                OR LOWER(TRIM(COALESCE(name, ''))) LIKE ?)
         ORDER BY CASE WHEN LOWER(TRIM(COALESCE(type, ''))) = 'ability' THEN 0 ELSE 1 END,
                  section_id ASC
         LIMIT 1`
      )
      .get(cleanLookup, `${cleanLookup} (%`) as { source: string } | undefined;
    const abSource = String(abRow?.source || '').trim().toLowerCase();
    if (abSource) {
      let bMap = booksMap;
      if (!bMap) {
        const bPath = path.join(process.cwd(), 'data', 'books.json');
        if (fs.existsSync(bPath)) {
          bMap = __getCachedBooksMap();
        }
      }
      const meta = (bMap && bMap[abSource]) || {};
      const abAbbr = String(
        meta.abbr || meta.abbreviation || meta.shortTitle || meta.short || meta.code || ''
      ).trim();
      if (abAbbr) bookSup = `<sup>${abAbbr}</sup>`;
    }
  }

  return { baseTitle, bookSup };
}

export function renderInlineH5Section(
  rawTitle: string,
  rawBody: string,
  db?: any,
  booksMap?: Record<string, any> | null
): string[] {
  const { baseTitle, bookSup } = splitTitleAndBookSup(rawTitle, db, booksMap);
  const inlineBody = rewriteLegacyEntityLinks(String(rawBody || ''), 'RU')
    .trim()
    .replace(/^\s*<(?:p|div)\b[^>]*>\s*/i, '')
    .replace(/\s*<\/(?:p|div)>\s*$/i, '')
    .replace(/<\/(?:p|div)>\s*<(?:p|div)\b[^>]*>/gi, '<br /><br />')
    .replace(/<\/?dfn\b[^>]*>/gi, '')
    .replace(/^\s*:\s*/, '')
    .trim();
  const h5Paras = inlineBody
    .split(/<br\s*\/?>\s*<br\s*\/?>/i)
    .map((seg) => seg.trim())
    .filter(Boolean);
  return h5Paras.map((seg, pIdx) => {
    const head = pIdx === 0 && baseTitle ? `<i>${baseTitle}</i>${bookSup}: ` : '';
    return `<p class="class-h5-inline"${CLASS_H5_INLINE_STYLE}>${head}${seg}</p>`;
  });
}

export function renderRuChildNode(
  row: RuSectionChildRow,
  db?: any,
  booksMap?: Record<string, any> | null
): string {
  const nm = String(row.name || '').trim().replace(/:$/, '');
  const b = rewriteLegacyEntityLinks(String(row.body || '').trim(), 'RU');
  if (!nm) return b;
  const plainHead = b.replace(/<[^>]+>/g, '').trim();
  if (plainHead.toLowerCase().startsWith(nm.toLowerCase())) return b;

  const subTag = String(row.subtype || '').trim().toLowerCase();
  if (subTag === 'h5') {
    return renderInlineH5Section(nm, b, db, booksMap).join('\n');
  }

  const isFeat = /\((?:\u042d\u043a\u0441|\u0421\u0432|\u041f\u0441|Ex|Su|Sp)\)$/i.test(nm);
  const depth = Number(row.depth || 1);
  const isExplicitHeading = /^h[2-4]$/.test(subTag);
  if ((isExplicitHeading || depth >= 2) && !isFeat) {
    const tag = isExplicitHeading ? subTag : 'h4';
    return `<${tag}>${nm}</${tag}>\n${b}`;
  }

  const lead = isFeat
    ? `<i class="ac-feat-lead">${nm}:</i> `
    : `<span class="textHeader">${nm}:</span> `;
  if (/^<p\b[^>]*>/i.test(b)) {
    return b.replace(/^<p\b([^>]*)>/i, `<p$1>${lead}`);
  }
  return `<p class="indent">${lead}${b}</p>`;
}

export function renderRuHeadingBlock(
  level: string,
  rawTitle: string,
  rawBody: string,
  db?: any,
  booksMap?: Record<string, any> | null,
  lang = 'RU'
): string[] {
  const lvl = String(level || '').trim().toLowerCase();
  const body = rewriteLegacyEntityLinks(String(rawBody || '').trim(), lang);
  if (lvl === 'h5') {
    return renderInlineH5Section(rawTitle, body, db, booksMap);
  }
  if (lvl === 'h6') {
    const cleanTitle = String(rawTitle || '').replace(/<[^>]+>/g, '').replace(/:\s*$/, '').trim();
    const inlineBody = body
      .replace(/^\s*<(?:p|div)\b[^>]*>\s*/i, '')
      .replace(/\s*<\/(?:p|div)>\s*$/i, '')
      .replace(/^\s*:\s*/, '')
      .trim();
    const head = cleanTitle ? `<b>${cleanTitle}:</b> ` : '';
    return inlineBody || head ? [`<p class="class-h6-inline">${head}${inlineBody}</p>`] : [];
  }
  const tag = /^h[2-4]$/.test(lvl) ? lvl : 'h3';
  const { baseTitle, bookSup } = splitTitleAndBookSup(rawTitle, db, booksMap);
  const out: string[] = [];
  if (baseTitle) {
    out.push(`<${tag}>${baseTitle}${bookSup}</${tag}>`);
  }
  if (body) {
    out.push(body);
  }
  return out;
}
