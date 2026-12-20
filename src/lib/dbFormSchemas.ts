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
  item: {
    label: 'Предмет',
    fields: [
      { key: 'aura', label: 'Аура' },
      { key: 'cl', label: 'УЗ' },
      { key: 'slot', label: 'Ячейка' },
      { key: 'price', label: 'Цена' },
      { key: 'weight', label: 'Вес' },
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
