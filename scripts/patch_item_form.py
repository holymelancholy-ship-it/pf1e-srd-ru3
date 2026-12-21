from pathlib import Path

HELPER_PART_1 = """
const ITEM_PROFILES = new Set([
  'item_weapon',
  'item_armor',
  'item_goods_services',
  'item_magic',
  'item_artifact',
]);

function resolveItemProfile(rawSubtype) {
  const s = String(rawSubtype || '').trim().toLowerCase();
  if (s.includes('artifact')) return 'item_artifact';
  if (s.includes('magic')) return 'item_magic';
  if (s.includes('goods')) return 'item_goods_services';
  if (s.includes('armor') || s.includes('shield')) return 'item_armor';
  return 'item_weapon';
}

function profileToItemSubtype(profile) {
  return profile.replace(/^item_/, '');
}

function parseItemBodyToFields(profile, rawBody, details) {
  let html = String(rawBody || '').trim();
  const pullBold = (label) => {
    const rx = new RegExp('<b>' + label + ':\\\\s*<\\\\/b>\\\\s*([^;<]+)', 'i');
    const m = html.match(rx);
    return m ? m[1].trim() : '';
  };
  const pullSection = (title) => {
    const rx = new RegExp(
      '<h4[^>]*>\\\\s*' + title + '\\\\s*<\\\\/h4>([\\\\s\\\\S]*?)(?=<h4\\\\b|$)',
      'i'
    );
    const m = html.match(rx);
    if (!m) return '';
    html = html.replace(m[0], '').trim();
    return m[1].trim();
  };

  if (profile === 'item_weapon') {
    const catM = html.match(/<p class="item-stat-line">([^<]+\\.)<\\/p>/i);
    if (catM) details.weapon_cat = catM[1].replace(/\\.$/, '').trim();
    details.dmg_s = details.dmg_s || pullBold('\\u0423\\u0440\\u043e\\u043d \\(\\u041d\\)');
    details.dmg_m = details.dmg_m || pullBold('\\u0423\\u0440\\u043e\\u043d \\(\\u0421\\)');
    details.crit = details.crit || pullBold('\\u041a\\u0440\\u0438\\u0442\\. \\u0443\\u0434\\u0430\\u0440');
    details.range = details.range || pullBold('\\u0414\\u0438\\u0441\\u0442\\u0430\\u043d\\u0446\\u0438\\u044f');
    details.dmg_type = details.dmg_type || pullBold('\\u0422\\u0438\\u043f');
    details.special = details.special || pullBold('\\u0421\\u0432\\u043e\\u0439\\u0441\\u0442\\u0432\\u0430');
  } else if (profile === 'item_armor') {
    details.ac_bonus = details.ac_bonus || pullBold('\\u041c\\u043e\\u0434\\u0438\\u0444\\u0438\\u043a\\u0430\\u0442\\u043e\\u0440 \\u0431\\u0440\\u043e\\u043d\\u0438\\/\\u0449\\u0438\\u0442\\u0430');
    details.max_dex = details.max_dex || pullBold('\\u041c\\u0430\\u043a\\u0441\\. \\u041b\\u0432\\u043a');
    details.acp = details.acp || pullBold('\\u0428\\u0442\\u0440\\u0430\\u0444 \\u0437\\u0430 \\u0434\\u043e\\u0441\\u043f\\u0435\\u0445\\u0438');
    details.asf = details.asf || pullBold('\\u0412\\u0435\\u0440\\u043e\\u044f\\u0442\\u043d\\u043e\\u0441\\u0442\\u044c \\u043f\\u0440\\u043e\\u0432\\u0430\\u043b\\u0430 \\u043c\\u0438\\u0441\\u0442\\u0438\\u0447\\u0435\\u0441\\u043a\\u043e\\u0433\\u043e \\u0437\\u0430\\u043a\\u043b\\u0438\\u043d\\u0430\\u043d\\u0438\\u044f');
    details.spd30 = details.spd30 || pullBold('\\u0421\\u043a\\u043e\\u0440\\u043e\\u0441\\u0442\\u044c \\(30 \\u0444\\u0443\\u0442\\u043e\\u0432\\)');
    details.spd20 = details.spd20 || pullBold('\\u0421\\u043a\\u043e\\u0440\\u043e\\u0441\\u0442\\u044c \\(20 \\u0444\\u0443\\u0442\\u043e\\u0432\\)');
  } else if (profile === 'item_goods_services') {
    details.goods_type = details.goods_type || pullBold('\\u0422\\u0438\\u043f');
    details.goods_subtype = details.goods_subtype || pullBold('\\u041f\\u043e\\u0434\\u0442\\u0438\\u043f');
    details.craft_dc = details.craft_dc || pullBold('\\u0421\\u041b \\u043f\\u0440\\u043e\\u0432\\u0435\\u0440\\u043a\\u0438 \\u0420\\u0435\\u043c\\u0435\\u0441\\u043b\\u0430 \\(\\u0430\\u043b\\u0445\\u0438\\u043c\\u0438\\u043a\\)');
    details.passage = details.passage || pullBold('\\u0426\\u0435\\u043d\\u0430 \\u043f\\u0440\\u043e\\u0435\\u0437\\u0434\\u0430 \\u0437\\u0430 \\u043c\\u0438\\u043b\\u044e');
  } else if (profile === 'item_artifact') {
    const st = pullSection('\\u041f\\u0410\\u0420\\u0410\\u041c\\u0415\\u0422\\u0420\\u042b');
    const ds = pullSection('\\u0423\\u041d\\u0418\\u0427\\u0422\\u041e\\u0416\\u0415\\u041d\\u0418\\u0415');
    if (st) details.statistics = st;
    if (ds) details.destruction = ds;
  } else if (profile === 'item_magic') {
    pullSection('\\u0421\\u041e\\u0417\\u0414\\u0410\\u041d\\u0418\\u0415');
  }

  const desc = pullSection('\\u041e\\u041f\\u0418\\u0421\\u0410\\u041d\\u0418\\u0415');
  if (desc) return desc;
  return html.replace(/<p class="item-stat-line">[\\s\\S]*?<\\/p>\\s*/gi, '').trim();
}
"""
HELPER_PART_2 = """
function buildItemBodyFromFields(profile, details, descHtml) {
  const lines = [];
  const joinRow = (pairs) => {
    const items = pairs
      .filter(([, v]) => String(v || '').trim())
      .map(([k, v]) => '<b>' + k + ':</b> ' + String(v).trim());
    if (items.length) lines.push('<p class="item-stat-line">' + items.join('; ') + '</p>');
  };

  if (profile === 'item_weapon') {
    if (details.weapon_cat) {
      const cat = String(details.weapon_cat).trim().replace(/\\.*$/, '');
      lines.push('<p class="item-stat-line">' + cat + '.</p>');
    }
    joinRow([
      ['\\u0426\\u0435\\u043d\\u0430', details.price],
      ['\\u0423\\u0440\\u043e\\u043d (\\u041d)', details.dmg_s],
      ['\\u0423\\u0440\\u043e\\u043d (\\u0421)', details.dmg_m],
    ]);
    joinRow([
      ['\\u041a\\u0440\\u0438\\u0442. \\u0443\\u0434\\u0430\\u0440', details.crit],
      ['\\u0414\\u0438\\u0441\\u0442\\u0430\\u043d\\u0446\\u0438\\u044f', details.range],
      ['\\u0412\\u0435\\u0441', details.weight],
      ['\\u0422\\u0438\\u043f', details.dmg_type],
    ]);
    joinRow([['\\u0421\\u0432\\u043e\\u0439\\u0441\\u0442\\u0432\\u0430', details.special]]);
  } else if (profile === 'item_armor') {
    joinRow([
      ['\\u0426\\u0435\\u043d\\u0430', details.price],
      ['\\u041c\\u043e\\u0434\\u0438\\u0444\\u0438\\u043a\\u0430\\u0442\\u043e\\u0440 \\u0431\\u0440\\u043e\\u043d\\u0438/\\u0449\\u0438\\u0442\\u0430', details.ac_bonus],
      ['\\u041c\\u0430\\u043a\\u0441. \\u041b\\u0432\\u043a', details.max_dex],
    ]);
    joinRow([
      ['\\u0428\\u0442\\u0440\\u0430\\u0444 \\u0437\\u0430 \\u0434\\u043e\\u0441\\u043f\\u0435\\u0445\\u0438', details.acp],
      ['\\u0412\\u0435\\u0440\\u043e\\u044f\\u0442\\u043d\\u043e\\u0441\\u0442\\u044c \\u043f\\u0440\\u043e\\u0432\\u0430\\u043b\\u0430 \\u043c\\u0438\\u0441\\u0442\\u0438\\u0447\\u0435\\u0441\\u043a\\u043e\\u0433\\u043e \\u0437\\u0430\\u043a\\u043b\\u0438\\u043d\\u0430\\u043d\\u0438\\u044f', details.asf],
    ]);
    joinRow([
      ['\\u0421\\u043a\\u043e\\u0440\\u043e\\u0441\\u0442\\u044c (30 \\u0444\\u0443\\u0442\\u043e\\u0432)', details.spd30],
      ['\\u0421\\u043a\\u043e\\u0440\\u043e\\u0441\\u0442\\u044c (20 \\u0444\\u0443\\u0442\\u043e\\u0432)', details.spd20],
      ['\\u0412\\u0435\\u0441', details.weight],
    ]);
  } else if (profile === 'item_goods_services') {
    joinRow([
      ['\\u0422\\u0438\\u043f', details.goods_type],
      ['\\u041f\\u043e\\u0434\\u0442\\u0438\\u043f', details.goods_subtype],
    ]);
    joinRow([['\\u0421\\u041b \\u043f\\u0440\\u043e\\u0432\\u0435\\u0440\\u043a\\u0438 \\u0420\\u0435\\u043c\\u0435\\u0441\\u043b\\u0430 (\\u0430\\u043b\\u0445\\u0438\\u043c\\u0438\\u043a)', details.craft_dc]]);
    joinRow([
      ['\\u0426\\u0435\\u043d\\u0430', details.price],
      ['\\u0426\\u0435\\u043d\\u0430 \\u043f\\u0440\\u043e\\u0435\\u0437\\u0434\\u0430 \\u0437\\u0430 \\u043c\\u0438\\u043b\\u044e', details.passage],
      ['\\u0412\\u0435\\u0441', details.weight],
    ]);
  } else {
    joinRow([
      ['\\u0410\\u0443\\u0440\\u0430', details.aura],
      ['\\u0423\\u0417', details.cl],
    ]);
    joinRow([
      ['\\u041a\\u0430\\u0442\\u0435\\u0433\\u043e\\u0440\\u0438\\u044f', details.slot],
      ['\\u0426\\u0435\\u043d\\u0430', profile === 'item_magic' ? details.price : ''],
      ['\\u0412\\u0435\\u0441', details.weight],
    ]);
  }
"""
HELPER_PART_3 = """
  const desc = String(descHtml || '').trim();
  if (desc) {
    lines.push('<h4 class="item-section-hdr">\\u041e\\u041f\\u0418\\u0421\\u0410\\u041d\\u0418\\u0415</h4>');
    lines.push(desc);
  }
  if (profile === 'item_magic') {
    const cItems = [];
    if (details.requirements) cItems.push('<b>\\u0422\\u0440\\u0435\\u0431\\u043e\\u0432\\u0430\\u043d\\u0438\\u044f:</b> ' + details.requirements);
    if (details.cost) cItems.push('<b>\\u0421\\u0442\\u043e\\u0438\\u043c\\u043e\\u0441\\u0442\\u044c:</b> ' + details.cost);
    if (cItems.length) {
      lines.push('<h4 class="item-section-hdr">\\u0421\\u041e\\u0417\\u0414\\u0410\\u041d\\u0418\\u0415</h4>');
      lines.push('<p class="item-stat-line">' + cItems.join('; ') + '</p>');
    }
  }
  if (profile === 'item_artifact') {
    if (details.statistics) {
      lines.push('<h4 class="item-section-hdr">\\u041f\\u0410\\u0420\\u0410\\u041c\\u0415\\u0422\\u0420\\u042b</h4>');
      lines.push(String(details.statistics).trim());
    }
    if (details.destruction) {
      lines.push('<h4 class="item-section-hdr">\\u0423\\u041d\\u0418\\u0427\\u0422\\u041e\\u0416\\u0415\\u041d\\u0418\\u0415</h4>');
      lines.push(String(details.destruction).trim());
    }
  }
  return lines.join('\\n');
}
"""

form_path = Path("src/components/DbEntryForm.astro")
txt = form_path.read_text(encoding="utf-8")

if "resolveItemProfile" not in txt:
    txt = txt.replace(
        "  <script>",
        "  <script>\n" + HELPER_PART_1 + HELPER_PART_2 + HELPER_PART_3,
        1,
    )

load_hook = """        if (row.entity_type === 'item') {
          const prof = resolveItemProfile(row.subtype);
          typeEl.value = prof;
          bodyEl.value = parseItemBodyToFields(prof, bodyEl.value, mergedDetails);
        }
        renderExtraFields(mergedDetails);"""
if "resolveItemProfile(row.subtype)" not in txt:
    txt = txt.replace("        renderExtraFields(mergedDetails);", load_hook, 1)

txt = txt.replace(
    "entity_type: typeEl.value,",
    "entity_type: ITEM_PROFILES.has(typeEl.value) ? 'item' : typeEl.value,",
)
txt = txt.replace(
    "subtype: details.parent_class || details.trait_type || subtypeEl.value,",
    "subtype: ITEM_PROFILES.has(typeEl.value) ? profileToItemSubtype(typeEl.value) : (details.parent_class || details.trait_type || subtypeEl.value),",
)
if "ITEM_PROFILES.has(typeEl.value) ? buildItemBodyFromFields" not in txt:
    txt = txt.replace(
        "              : bodyEl.value,",
        "              : ITEM_PROFILES.has(typeEl.value)\n"
        "                ? buildItemBodyFromFields(typeEl.value, details, bodyEl.value)\n"
        "                : bodyEl.value,",
        1,
    )

form_path.write_text(txt, encoding="utf-8")
print("OK: DbEntryForm.astro wired to 5 item profiles")
