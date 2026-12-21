export type BucketKey = 'class' | 'prestige' | 'creature' | 'npc';

const KNOWN_ROOT_FOLDERS = new Set([
  'class',
  'creature',
  'spell',
  'feat',
  'affliction',
  'animal_companion',
  'trait',
  'racial_trait',
  'skill',
  'class_archetype',
  'drawback',
  'haunt',
  'item',
  'mundane_item',
  'weapon',
  'armor',
  'goods_services',
  'magic_item',
  'artifact',
  'mythic_spell',
  'race',
  'rules',
  'settlement',
  'trap',
  'vehicle',
]);

export const parseEntryPath = (id: string) => {
  const parts = id.replace(/\\/g, '/').replace(/^\/+/, '').split('/').filter(Boolean);
  const folderIdx = parts.findIndex((p) => KNOWN_ROOT_FOLDERS.has(p.toLowerCase()));

  if (folderIdx >= 2) {
    return {
      parts,
      lang: parts[folderIdx - 2] || '',
      book: parts[folderIdx - 1] || '',
      folder: parts[folderIdx].toLowerCase(),
      tail: parts.slice(folderIdx + 1),
    };
  }

  return {
    parts,
    lang: parts[0] || '',
    book: parts[1] || '',
    folder: (parts[2] || '').toLowerCase(),
    tail: parts.slice(3),
  };
};

export const detectClassOrCreatureBucket = (
  entry: { id: string; data: Record<string, any> }
): BucketKey | null => {
  const { folder, tail } = parseEntryPath(entry.id);
  const lowerTail = tail.map((s) => s.toLowerCase());
  const subtype = String(entry.data?.subtype || '').toLowerCase();
  const url = String(entry.data?.url || '').toLowerCase();

  if (folder === 'class') {
    if (
      lowerTail.includes('npc') ||
      lowerTail.includes('npc_class') ||
      lowerTail.includes('npc_classes') ||
      subtype.includes('npc') ||
      url.includes('npc class') ||
      url.includes('/npc/')
    ) {
      return 'npc';
    }
    if (
      lowerTail.includes('prestige') ||
      lowerTail.includes('prestige_class') ||
      lowerTail.includes('prestige_classes') ||
      subtype.includes('prestige') ||
      url.includes('prestige class') ||
      url.includes('/prestige/')
    ) {
      return 'prestige';
    }
    return 'class';
  }

  if (folder === 'creature') {
    if (lowerTail.includes('npc') || subtype.includes('npc') || url.includes('/npc/')) {
      return 'npc';
    }
    return 'creature';
  }

  return null;
};

export const getBucketSlug = (
  entry: { id: string; data: Record<string, any> },
  bucket: BucketKey
): string => {
  const { folder, tail } = parseEntryPath(entry.id);
  const rawSlug = tail.join('/');
  if (bucket === 'npc') {
    const cleanTail = tail[0]?.toLowerCase() === 'npc' ? tail.slice(1).join('/') : rawSlug;
    return `${folder}/${cleanTail}`;
  }
  return rawSlug;
};
