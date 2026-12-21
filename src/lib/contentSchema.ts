export interface CategoryMeta {
  label: string;
  group: string;
  subDirHint: string;
}

export const CONTENT_CATEGORIES: Record<string, CategoryMeta> = {
  affliction: {
    label: 'Недуги (affliction)',
    group: 'Недуги',
    subDirHint: 'poison, disease, curse, addiction, insanity, madness, infestation, ingested, injury',
  },
  animal_companion: {
    label: 'Верные звери (animal_companion)',
    group: 'Статблоки',
    subDirHint: 'base',
  },
  army: {
    label: 'Армии (army)',
    group: 'Королевство и армии',
    subDirHint: 'обычно без подпапки',
  },
  class: {
    label: 'Классы (class)',
    group: 'Классы и архетипы',
    subDirHint: 'core, base, npc, prestige',
  },
  class_archetype: {
    label: 'Архетипы (class_archetype)',
    group: 'Классы и архетипы',
    subDirHint: 'имя родительского класса: fighter, wizard, rogue и т. д.',
  },
  creature: {
    label: 'Существа (creature)',
    group: 'Статблоки',
    subDirHint: 'пусто для обычного, либо familiar, mythic, npc',
  },
  drawback: {
    label: 'Недостатки (drawback)',
    group: 'Персонаж',
    subDirHint: 'обычно без подпапки',
  },
  feat: {
    label: 'Черты (feat)',
    group: 'Персонаж',
    subDirHint: 'обычно без подпапки',
  },
  haunt: {
    label: 'Видения (haunt)',
    group: 'Опасности',
    subDirHint: 'обычно без подпапки',
  },
  item: {
    label: 'Предметы (item)',
    group: 'Предметы',
    subDirHint: 'ring, neck, head, headband, shoulders, body, chest, belt, hands, arms, wrist, feet, eyes, armor, shield, weapon, material',
  },
  mundane_item: {
    label: 'Обычные предметы',
    group: 'Предметы',
    subDirHint: 'ring, neck, head, headband, shoulders, body, chest, belt, hands, arms, wrist, feet, eyes, armor, shield, weapon, material',
  },
  weapon: {
    label: 'Оружие',
    group: 'Предметы',
    subDirHint: 'ring, neck, head, headband, shoulders, body, chest, belt, hands, arms, wrist, feet, eyes, armor, shield, weapon, material',
  },
  armor: {
    label: 'Броня и щиты',
    group: 'Предметы',
    subDirHint: 'ring, neck, head, headband, shoulders, body, chest, belt, hands, arms, wrist, feet, eyes, armor, shield, weapon, material',
  },
  goods_services: {
    label: 'Товары и услуги',
    group: 'Предметы',
    subDirHint: 'ring, neck, head, headband, shoulders, body, chest, belt, hands, arms, wrist, feet, eyes, armor, shield, weapon, material',
  },
  magic_item: {
    label: 'Волшебные предметы',
    group: 'Предметы',
    subDirHint: 'ring, neck, head, headband, shoulders, body, chest, belt, hands, arms, wrist, feet, eyes, armor, shield, weapon, material',
  },
  artifact: {
    label: 'Артефакты',
    group: 'Предметы',
    subDirHint: 'ring, neck, head, headband, shoulders, body, chest, belt, hands, arms, wrist, feet, eyes, armor, shield, weapon, material',
  },
  kingdom_resource: {
    label: 'Ресурсы королевства (kingdom_resource)',
    group: 'Королевство и армии',
    subDirHint: 'обычно без подпапки',
  },
  mythic_spell: {
    label: 'Мифические заклинания (mythic_spell)',
    group: 'Заклинания',
    subDirHint: 'mythic_spell или пусто',
  },
  race: {
    label: 'Народы (race)',
    group: 'Народы и особенности',
    subDirHint: 'core_race, featured_race, standard_race, uncommon_race, monster_race',
  },
  racial_trait: {
    label: 'Особенности народов (racial_trait)',
    group: 'Народы и особенности',
    subDirHint: 'народ в единственном числе: dwarf, elf, human, gnome, halfling и т. д.',
  },
  resource: {
    label: 'Постройки и организации (resource)',
    group: 'Королевство и армии',
    subDirHint: 'building, room, room_augmentation, team, manager, organization',
  },
  settlement: {
    label: 'Поселения (settlement)',
    group: 'Королевство и армии',
    subDirHint: 'обычно без подпапки',
  },
  skill: {
    label: 'Навыки (skill)',
    group: 'Персонаж',
    subDirHint: 'обычно без подпапки',
  },
  spell: {
    label: 'Заклинания (spell)',
    group: 'Заклинания',
    subDirHint: 'пусто или mythic_spell',
  },
  trait: {
    label: 'Штрихи (trait)',
    group: 'Персонаж',
    subDirHint: 'combat, magic, social, faith, religion, regional, region, race, campaign, racial_*',
  },
  trap: {
    label: 'Ловушки (trap)',
    group: 'Опасности',
    subDirHint: 'пусто или ranger_trap',
  },
  order: {
    label: 'Ордены',
    group: 'Опасности',
    subDirHint: 'пусто или ranger_trap',
  },
  domain: {
    label: 'Сферы',
    group: 'Опасности',
    subDirHint: 'пусто или ranger_trap',
  },
  god: {
    label: 'Боги',
    group: 'Опасности',
    subDirHint: 'пусто или ranger_trap',
  },
  ability: {
    label: 'Классовые способности',
    group: 'Опасности',
    subDirHint: 'пусто или ranger_trap',
  },
  vehicle: {
    label: 'Транспорт (vehicle)',
    group: 'Техника и транспорт',
    subDirHint: 'обычно без подпапки',
  },
    rules: {
    label: 'Правила (rules)',
    group: 'Правила',
    subDirHint: 'подраздел правил или пусто',
  },

};
