export type EntityFieldInputType = 'text' | 'textarea' | 'number';

export interface EntityFieldDef {
  key: string;
  labelRu: string;
  labelEng: string;
  type: EntityFieldInputType;
  hideInSummary?: boolean;
  scope?: 'base' | 'advancement' | 'both';
}

export interface EntitySectionDef {
  key: string;
  labelRu: string;
  labelEng: string;
  required?: boolean;
  repeatable?: boolean;
}

export interface EntitySchemaDef {
  type: string;
  labelRu: string;
  labelEng: string;
  detailsTable?: string;
  storage: 'details_table' | 'props_json';
  supportsAdvancement?: boolean;
  fields: EntityFieldDef[];
  sections?: EntitySectionDef[];
}

export const ENTITY_SCHEMAS: Record<string, EntitySchemaDef> = {
  inquisition: {
    type: 'inquisition',
    labelRu: 'Инквизиция',
    labelEng: 'Inquisition',
    detailsTable: 'ru_domain_details',
    storage: 'details_table',
    supportsAdvancement: false,
    fields: [
      { key: 'deities', labelRu: 'Божества', labelEng: 'Deities', type: 'text' },
    ],
    sections: [
      { key: 'granted_powers', labelRu: 'Дарованные силы', labelEng: 'Granted Powers', required: true },
    ],
  },
  subdomain: {
    type: 'subdomain',
    labelRu: 'Подсфера',
    labelEng: 'Subdomain',
    detailsTable: 'ru_domain_details',
    storage: 'details_table',
    supportsAdvancement: false,
    fields: [
      { key: 'deities', labelRu: 'Божества', labelEng: 'Deities', type: 'text' },
      { key: 'associated_domains', labelRu: 'Связанные сферы', labelEng: 'Associated Domains', type: 'text' },
      { key: 'replacement_power', labelRu: 'Заменяемая дарованная сила', labelEng: 'Replacement Power', type: 'text' },
      { key: 'replacement_spells', labelRu: 'Заменяемые заклинания сферы', labelEng: 'Replacement Domain Spells', type: 'text' },
    ],
    sections: [
      { key: 'granted_powers', labelRu: 'Дарованные силы', labelEng: 'Granted Powers', required: true },
      { key: 'replacement_spells', labelRu: 'Заменяемые заклинания сферы', labelEng: 'Replacement Domain Spells', required: true },
    ],
  },
  domain: {
    type: 'domain',
    labelRu: 'Сфера / Подсфера',
    labelEng: 'Domain / Subdomain',
    detailsTable: '',
    storage: 'sections',
    supportsAdvancement: false,
    fields: [],
    sections: [
      { key: 'granted_powers', labelRu: 'Дарованные силы', labelEng: 'Granted Powers', required: true },
      { key: 'domain_spells', labelRu: 'Заклинания сферы', labelEng: 'Domain Spells', required: true },
    ],
  },
  class: {
    type: 'class',
    labelRu: 'Класс',
    labelEng: 'Class',
    detailsTable: 'ru_class_details',
    storage: 'details_table',
    supportsAdvancement: false,
    fields: [
      { key: 'alignment', labelRu: 'Мировоззрение', labelEng: 'Alignment', type: 'text' },
      { key: 'hit_die', labelRu: 'Кость здоровья', labelEng: 'Hit Die', type: 'text' },
      { key: 'startingWealth', labelRu: 'Стартовое богатство', labelEng: 'Starting Wealth', type: 'text' },
      { key: 'skillRanksPerLevel', labelRu: 'Пункты навыков за уровень', labelEng: 'Skill Ranks per Level', type: 'text' },
      { key: 'parentClasses', labelRu: 'Родительские классы', labelEng: 'Parent Classes', type: 'text' },
    ],
    sections: [
      { key: 'role', labelRu: 'Роль', labelEng: 'Role', required: true },
      { key: 'class_skills', labelRu: 'Классовые навыки', labelEng: 'Class Skills', required: true },
      { key: 'table', labelRu: 'Таблица развития', labelEng: 'Class Table', required: true },
      { key: 'class_feature', labelRu: 'Классовые особенности', labelEng: 'Class Features', required: true, repeatable: true },
      { key: 'favored_races', labelRu: 'Предпочитаемые народы', labelEng: 'Favored Class Bonuses' },
      { key: 'ex_class', labelRu: 'Бывшие представители класса', labelEng: 'Ex-Members' },
    ],
  },
  rules: {
    type: 'rules',
    labelRu: 'Правила',
    labelEng: 'Rules',
    storage: 'props_json',
    supportsAdvancement: false,
    fields: [
      { key: 'chapter', labelRu: 'Раздел правил', labelEng: 'Chapter', type: 'text' },
      { key: 'summary', labelRu: 'Краткое описание', labelEng: 'Summary', type: 'textarea' },
      { key: 'see_also', labelRu: 'См. также', labelEng: 'See Also', type: 'text' },
    ],
  },
  animal_companion: {
    type: 'animal_companion',
    labelRu: 'Верный зверь',
    labelEng: 'Animal Companion',
    detailsTable: 'ru_animal_companion_details',
    storage: 'details_table',
    supportsAdvancement: true,
    fields: [
      { key: 'level', labelRu: 'Уровень развития', labelEng: 'Advancement Level', type: 'text', hideInSummary: true, scope: 'advancement' },
      { key: 'size', labelRu: 'Размер', labelEng: 'Size', type: 'text' },
      { key: 'speed', labelRu: 'Скорость', labelEng: 'Speed', type: 'text' },
      { key: 'ac', labelRu: 'КБ', labelEng: 'AC', type: 'text' },
      { key: 'attack', labelRu: 'Атака', labelEng: 'Attack', type: 'text' },
      { key: 'cmd', labelRu: 'ЗБМ', labelEng: 'CMD', type: 'text' },
      { key: 'ability_scores', labelRu: 'Характеристики', labelEng: 'Ability Scores', type: 'text' },
      { key: 'special_qualities', labelRu: 'Особенности', labelEng: 'Special Qualities', type: 'text' },
      { key: 'special_attacks', labelRu: 'Особые атаки', labelEng: 'Special Attacks', type: 'text' },
      { key: 'special_abilities', labelRu: 'Особые способности', labelEng: 'Special Abilities', type: 'textarea' },
      { key: 'bonus_feat', labelRu: 'Доп. черта', labelEng: 'Bonus Feat', type: 'text' },
    ],
  },
};

export function getEntitySchema(entityType: string): EntitySchemaDef | null {
  return ENTITY_SCHEMAS[String(entityType || '').trim().toLowerCase()] || null;
}

export function stripInlineHtml(raw: unknown): string {
  return String(raw ?? '')
    .replace(/<a\b[^>]*>([\s\S]*?)<\/a>/gi, '$1')
    .replace(/<[^>]+>/g, '')
    .replace(/\s+/g, ' ')
    .trim();
}

export function formatEntityFieldsLine(
  entityType: string,
  record: Record<string, unknown> | null | undefined,
  isEng = false
): string {
  const schema = getEntitySchema(entityType);
  if (!schema || !record) return '';
  return schema.fields
    .filter((f) => !f.hideInSummary)
    .map((f) => {
      const val = stripInlineHtml(record[f.key]);
      const lbl = isEng ? f.labelEng : f.labelRu;
      return val ? `<b>${lbl}:</b> ${val}` : '';
    })
    .filter(Boolean)
    .join('; ');
}

export function renderAnimalCompanionBlocks(
  baseDetails: Record<string, unknown> | null | undefined,
  advDetailsList: Array<Record<string, unknown>>,
  isEng = false
): string {
  const blocks: string[] = [];
  const baseLine = formatEntityFieldsLine('animal_companion', baseDetails, isEng);
  if (baseLine) {
    const hdr = isEng
      ? 'Starting Statistics:'
      : 'Начальные параметры:';
    blocks.push(`<p><b>${hdr}</b></p>\n<p class="indent">${baseLine}</p>`);
  }
  for (const adv of advDetailsList) {
    const advLine = formatEntityFieldsLine('animal_companion', adv, isEng);
    if (!advLine) continue;
    const lvl = String(adv.level ?? '').replace(/[^\d]/g, '').trim() || '?';
    const hdr = isEng
      ? `${lvl}th-Level Advancement:`
      : `Изменения на ${lvl} уровне:`;
    blocks.push(`<p><b>${hdr}</b></p>\n<p class="indent">${advLine}</p>`);
  }
  return blocks.join('\n');
}
