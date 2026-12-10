export function path(route = '', params = {}) {
  const base = import.meta.env.BASE_URL.replace(/\/$/, '');
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value));
  return `${base}/${route}${query.size ? `?${query}` : ''}`;
}

export function human(value) {
  return value?.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase()) ?? '';
}

export const release = 'https://github.com/alastairherd/puritas-ontology/releases/tag/v2.1.0';

export function eeboReaderPath(work, heading) {
  const tcpId = work.eebo?.match(
    /^https:\/\/quod\.lib\.umich\.edu\/e\/eebo2?\/([A-Z]\d{5})\.\d+\.\d+$/,
  )?.[1];
  if (!tcpId) return undefined;
  return path('eebo/', { id: tcpId, work: work.id, title: work.title, heading });
}
