import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';

let catalog;
let workMap;
export function getCatalog() {
  if (!catalog) {
    try {
      catalog = JSON.parse(readFileSync('.generated/catalog.json', 'utf8'));
      workMap = new Map(catalog.works.map((work) => [work.id, work]));
    } catch (error) {
      if (error.code === 'ENOENT') {
        throw new Error('Run npm run data:local or npm run data:release before starting Astro.', { cause: error });
      }
      throw error;
    }
  }
  return catalog;
}

export function getWork(id) {
  getCatalog();
  return workMap.get(id);
}

export function authorSlug(name) {
  const namePart = name.normalize('NFKD').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  const hash = createHash('sha256').update(name).digest('hex').slice(0, 12);
  return namePart ? `${namePart}-${hash}` : hash;
}

export function textList(value) {
  if (!value) return [];
  try {
    const items = JSON.parse(value);
    return Array.isArray(items) ? items.filter((item) => typeof item === 'string' && item) : [];
  } catch {
    return [value];
  }
}
