export function path(route = '', params = {}) {
  const base = import.meta.env.BASE_URL.replace(/\/$/, '');
  const query = new URLSearchParams(Object.entries(params).filter(([, value]) => value));
  return `${base}/${route}${query.size ? `?${query}` : ''}`;
}

export function human(value) {
  return value?.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase()) ?? '';
}

export const release = 'https://github.com/alastairherd/puritas-ontology/releases/tag/v1.0.0';

export function eeboFullText(source, heading) {
  const url = new URL(source);
  if (url.hostname === 'quod.lib.umich.edu' && url.pathname.startsWith('/e/eebo/')) {
    url.search = 'rgn=main;view=fulltext';
    if (heading) {
      const phrase = encodeURIComponent(heading.trim().replace(/\s+/g, ' ')).replaceAll('-', '%2D');
      if (phrase) url.hash = `:~:text=${phrase}`;
    }
  }
  return url.href;
}
