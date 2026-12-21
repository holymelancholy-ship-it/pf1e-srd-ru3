export interface FormFieldDef {
  key: string;
  label: string;
  multiline?: boolean;
  placeholder?: string;
}

export const DB_ENTITY_SCHEMAS: Record<
  string,
  { label: string; fields: FormFieldDef[] }
> = {
  class: {
    label: 'Класс',
    fields: [
      { key: 'hit_die', label: 'Кость здоровья', placeholder: 'd10' },
      { key: 'alignment', label: 'Мировоззрение', placeholder: 'Любое' },
    ],
  },
  prestige: {
    label: 'Престиж-класс',
    fields: [
      { key: 'hit_die', label: 'Кость здоровья', placeholder: 'd8' },
      { key: 'alignment', label: 'Мировоззрение' },
    ],
  },
  class_archetype: {
    label: 'Архетип класса',
    fields: [{ key: 'parent_class', label: 'Родительский класс', placeholder: 'arcanist' }],
  },
  feat: {
    label: 'Черта',
    fields: [
      { key: 'feat_type', label: 'Тип черты' },
      { key: 'prerequisites', label: 'Требования' },
      { key: 'benefit', label: 'Преимущество' },
      { key: 'normal', label: 'Обычно' },
      { key: 'special', label: 'Примечание' },
    ],
  },
  spell: {
    label: 'Заклинание',
    fields: [
      { key: 'school', label: 'Школа', placeholder: 'Воплощение' },
      { key: 'level_text', label: 'Круг / классы', placeholder: 'волшебник 3' },
      { key: 'casting_time', label: 'Время сотворения', placeholder: '1 основное действие' },
      { key: 'component_text', label: 'Компоненты', placeholder: 'С, Ж, М' },
      { key: 'range', label: 'Дистанция' },
      { key: 'duration', label: 'Длительность' },
      { key: 'saving_throw', label: 'Испытание' },
      { key: 'spell_resistance', label: 'Устойчивость к магии' },
    ],
  },
  item_weapon: {
    label: '\u041f\u0440\u0435\u0434\u043c\u0435\u0442: \u041e\u0440\u0443\u0436\u0438\u0435',
    fields: [
      { key: 'price', label: '\u0426\u0435\u043d\u0430' },
      { key: 'weight', label: '\u0412\u0435\u0441' },
      { key: 'weapon_cat', label: '\u041a\u0430\u0442\u0435\u0433\u043e\u0440\u0438\u044f' },
      { key: 'dmg_s', label: '\u0423\u0440\u043e\u043d (\u041d)' },
      { key: 'dmg_m', label: '\u0423\u0440\u043e\u043d (\u0421)' },
      { key: 'crit', label: '\u041a\u0440\u0438\u0442. \u0443\u0434\u0430\u0440' },
      { key: 'range', label: '\u0414\u0438\u0441\u0442\u0430\u043d\u0446\u0438\u044f' },
      { key: 'dmg_type', label: '\u0422\u0438\u043f' },
      { key: 'special', label: '\u0421\u0432\u043e\u0439\u0441\u0442\u0432\u0430' },
    ],
  },
  item_armor: {
    label: '\u041f\u0440\u0435\u0434\u043c\u0435\u0442: \u0411\u0440\u043e\u043d\u044f \u0438 \u0449\u0438\u0442\u044b',
    fields: [
      { key: 'price', label: '\u0426\u0435\u043d\u0430' },
      { key: 'weight', label: '\u0412\u0435\u0441' },
      { key: 'ac_bonus', label: '\u041c\u043e\u0434\u0438\u0444\u0438\u043a\u0430\u0442\u043e\u0440 \u0431\u0440\u043e\u043d\u0438/\u0449\u0438\u0442\u0430' },
      { key: 'max_dex', label: '\u041c\u0430\u043a\u0441. \u041b\u0432\u043a' },
      { key: 'acp', label: '\u0428\u0442\u0440\u0430\u0444 \u0437\u0430 \u0434\u043e\u0441\u043f\u0435\u0445\u0438' },
      { key: 'asf', label: '\u041f\u0440\u043e\u0432\u0430\u043b \u043c\u0438\u0441\u0442. \u0437\u0430\u043a\u043b.' },
      { key: 'spd30', label: '\u0421\u043a\u043e\u0440\u043e\u0441\u0442\u044c (30 \u0444\u0443\u0442\u043e\u0432)' },
      { key: 'spd20', label: '\u0421\u043a\u043e\u0440\u043e\u0441\u0442\u044c (20 \u0444\u0443\u0442\u043e\u0432)' },
    ],
  },
  item_goods_services: {
    label: '\u041f\u0440\u0435\u0434\u043c\u0435\u0442: \u0422\u043e\u0432\u0430\u0440\u044b \u0438 \u0443\u0441\u043b\u0443\u0433\u0438',
    fields: [
      { key: 'goods_type', label: '\u0422\u0438\u043f' },
      { key: 'goods_subtype', label: '\u041f\u043e\u0434\u0442\u0438\u043f' },
      { key: 'craft_dc', label: '\u0421\u041b \u0420\u0435\u043c\u0435\u0441\u043b\u0430' },
      { key: 'price', label: '\u0426\u0435\u043d\u0430' },
      { key: 'passage', label: '\u0426\u0435\u043d\u0430 \u043f\u0440\u043e\u0435\u0437\u0434\u0430 \u0437\u0430 \u043c\u0438\u043b\u044e' },
      { key: 'weight', label: '\u0412\u0435\u0441' },
    ],
  },
  item_magic: {
    label: '\u041f\u0440\u0435\u0434\u043c\u0435\u0442: \u0412\u043e\u043b\u0448\u0435\u0431\u043d\u044b\u0439',
    fields: [
      { key: 'aura', label: '\u0410\u0443\u0440\u0430' },
      { key: 'cl', label: '\u0423\u0417' },
      { key: 'slot', label: '\u042f\u0447\u0435\u0439\u043a\u0430' },
      { key: 'price', label: '\u0426\u0435\u043d\u0430' },
      { key: 'weight', label: '\u0412\u0435\u0441' },
      { key: 'requirements', label: '\u0422\u0440\u0435\u0431\u043e\u0432\u0430\u043d\u0438\u044f \u0441\u043e\u0437\u0434\u0430\u043d\u0438\u044f' },
      { key: 'cost', label: '\u0421\u0442\u043e\u0438\u043c\u043e\u0441\u0442\u044c \u0441\u043e\u0437\u0434\u0430\u043d\u0438\u044f' },
    ],
  },
  item_artifact: {
    label: '\u041f\u0440\u0435\u0434\u043c\u0435\u0442: \u0410\u0440\u0442\u0435\u0444\u0430\u043a\u0442',
    fields: [
      { key: 'aura', label: '\u0410\u0443\u0440\u0430' },
      { key: 'cl', label: '\u0423\u0417' },
      { key: 'slot', label: '\u042f\u0447\u0435\u0439\u043a\u0430' },
      { key: 'weight', label: '\u0412\u0435\u0441' },
      { key: 'statistics', label: '\u041f\u0430\u0440\u0430\u043c\u0435\u0442\u0440\u044b' },
      { key: 'destruction', label: '\u0423\u043d\u0438\u0447\u0442\u043e\u0436\u0435\u043d\u0438\u0435' },
    ],
  },
  item: {
    label: 'Предмет',
    fields: [
      { key: 'aura', label: 'Аура' },
      { key: 'cl', label: 'УЗ' },
      { key: 'slot', label: 'Ячейка' },
      { key: 'price', label: 'Цена' },
      { key: 'weight', label: 'Вес' },
      { key: 'requirements', label: 'Требования создания' },
      { key: 'skill', label: 'Навык' },
      { key: 'cr_increase', label: 'Рост КО' },
      { key: 'cost', label: 'Стоимость создания' },
    ],
  },
  race: {
    label: 'Народ',
    fields: [{ key: 'subtype', label: 'Категория народа', placeholder: 'core_race' }],
  },
  racial_trait: {
    label: 'Особенность народа',
    fields: [{ key: 'race', label: 'Народ' }],
  },
  skill: {
    label: 'Навык',
    fields: [
      { key: 'attribute', label: 'Характеристика', placeholder: 'Ловкость' },
      { key: 'trained_only', label: 'Только изученный', placeholder: 'Да / Нет' },
      { key: 'armor_check_penalty', label: 'Штраф за доспех', placeholder: 'Да / Нет' },
    ],
  },
  trait: {
    label: 'Штрих',
    fields: [
      { key: 'trait_type', label: 'Тип штриха', placeholder: 'basic:combat, regional, race:kobold...' },
      { key: 'prerequisites', label: 'Требования' },
    ],
  },
  affliction: {
    label: 'Недуг',
    fields: [
      { key: 'contracted', label: 'Заражение' },
      { key: 'save', label: 'Испытание' },
      { key: 'onset', label: 'Инкубационный период' },
      { key: 'frequency', label: 'Частота' },
      { key: 'effect', label: 'Эффект' },
      { key: 'initial_effect', label: 'Начальный эффект' },
      { key: 'secondary_effect', label: 'Вторичный эффект' },
      { key: 'cure', label: 'Лечение' },
      { key: 'cost', label: 'Стоимость' },
    ],
  },
  trap: {
    label: 'Ловушка',
    fields: [
      { key: 'cr', label: 'КО' },
      { key: 'trap_type', label: 'Тип' },
      { key: 'perception', label: 'Внимание (СЛ)' },
      { key: 'disable_device', label: 'Механика (СЛ)' },
      { key: 'trigger', label: 'Условие' },
      { key: 'reset', label: 'Перезарядка' },
      { key: 'duration', label: 'Длительность' },
      { key: 'effect', label: 'Действие' },
    ],
  },
  creature: {
    label: 'Существо',
    fields: [
      { key: 'cr', label: 'КО' },
      { key: 'creature_type', label: 'Тип существа' },
    ],
  },
  npc: {
    label: 'Персонаж ведущего',
    fields: [{ key: 'cr', label: 'КО / КЗ' }],
  },
    animal_companion: {
    label: 'Верный зверь',
    fields: [
      { key: 'size', label: 'Размер', placeholder: 'Небольшой, Средний, Крупный' },
      { key: 'speed', label: 'Скорость', placeholder: '20 футов' },
      { key: 'ac', label: 'Класс брони', placeholder: '+1 естественная броня' },
      { key: 'attack', label: 'Атака', placeholder: 'укус (1d6)' },
      { key: 'ability_scores', label: 'Характеристики', placeholder: 'Сил 15, Лвк 13...' },
      { key: 'special_attacks', label: 'Особые атаки' },
      { key: 'special_qualities', label: 'Особые качества' },
      { key: 'special_abilities', label: 'Особые способности (навыки, языки)' },
      { key: 'cmd', label: 'ЗБМ' },
      { key: 'bonus_feat', label: 'Дополнительная черта' },
      { key: 'level', label: 'Уровень', placeholder: '' },
    ],
  },

};
