import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';

// Сохраняем полный путь (например: "RU/core_rulebook/spell/fireball"),
// чтобы файлы из ENG и RU и из разных книг не перезаписывали друг друга
const preservePathId = ({ entry }: { entry: string }) =>
  entry.replace(/\\/g, '/').replace(/\.json$/i, '');

// Базовая схема для всех сущностей PSRD (поддерживает и оригинал, и ваши *_ru поля)
const baseSrdSchema = z.object({
  name: z.string().nullable().optional(),
  name_ru: z.string().nullable().optional(),
  type: z.string().nullable().optional(),
  subtype: z.string().nullable().optional(),
  source: z.string().nullable().optional(),
  url: z.string().nullable().optional(),
  body: z.string().nullable().optional(),
  body_ru: z.string().nullable().optional(),
  description: z.string().nullable().optional(),
  description_ru: z.string().nullable().optional(),
  sections: z.array(z.any()).nullable().optional(),
  sections_ru: z.any().nullable().optional(),
}).passthrough();

// Хелпер для подключения любой категории по всем языкам (ENG/RU) и книгам
const createCollection = (categoryFolder: string) =>
  defineCollection({
    loader: glob({
      pattern: `*/*/${categoryFolder}/**/*.json`,
      base: './src/content',
      generateId: preservePathId,
    }),
    schema: baseSrdSchema,
  });

export const collections = {
  affliction: createCollection('affliction'),
  animal_companion: createCollection('animal_companion'),
  army: createCollection('army'),
  class: createCollection('class'),
  class_archetype: createCollection('class_archetype'),
  creature: createCollection('creature'),
  drawback: createCollection('drawback'),
  feat: createCollection('feat'),
  haunt: createCollection('haunt'),
  item: createCollection('item'),
  kingdom_resource: createCollection('kingdom_resource'),
  mythic_spell: createCollection('mythic_spell'),
  race: createCollection('race'),
  racial_trait: createCollection('racial_trait'),
  resource: createCollection('resource'),
  rules: createCollection('rules'),
  settlement: createCollection('settlement'),
  skill: createCollection('skill'),
  spell: createCollection('spell'),
  trait: createCollection('trait'),
  trap: createCollection('trap'),
  vehicle: createCollection('vehicle'),
};
