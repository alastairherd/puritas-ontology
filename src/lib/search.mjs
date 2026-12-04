const aliases = {
  psalm: 'psalms', psa: 'psalms', psal: 'psalms', 'song of songs': 'song of solomon',
  canticles: 'song of solomon', cant: 'song of solomon', eccles: 'ecclesiastes',
  prov: 'proverbs', matt: 'matthew', mat: 'matthew', rom: 'romans', eph: 'ephesians',
  phil: 'philippians', col: 'colossians', gal: 'galatians', heb: 'hebrews',
  rev: 'revelation', gen: 'genesis', exod: 'exodus', deut: 'deuteronomy',
  isa: 'isaiah', jer: 'jeremiah', ezek: 'ezekiel', dan: 'daniel', cor: 'corinthians',
  thess: 'thessalonians', tim: 'timothy', pet: 'peter',
};
const ordinals = { i: '1', ii: '2', iii: '3' };

export function normalize(value = '') {
  return value.normalize('NFKD').replace(/\p{Mark}/gu, '').toLowerCase();
}

export function scriptureKey(query) {
  const match = normalize(query).trim().match(/^(?:(i{1,3}|[123])\s*)?([a-z]+(?:\s+of\s+[a-z]+)?)\.?\s*(?:ch(?:ap)?\.?\s*)?(\d+)?(?:\s*[:.]\s*\d+(?:\s*[-–]\s*\d+)?)?\s*$/);
  if (!match) return null;
  const [, number, rawBook, chapter] = match;
  const name = rawBook.replace(/\s+/g, ' ');
  const book = [ordinals[number] ?? number, aliases[name] ?? name].filter(Boolean).join(' ');
  return { book, chapter: chapter ? String(Number(chapter)) : undefined };
}

export function scriptureMatches(index, query) {
  const reference = scriptureKey(query);
  if (!reference || !Object.hasOwn(index, reference.book)) return [];
  const chapters = index[reference.book];
  return reference.chapter
    ? chapters[reference.chapter] ?? []
    : Array.from(new Set(Object.values(chapters).flat())).sort((left, right) => left - right);
}

export function filterCatalogue(works, filters) {
  const terms = normalize(filters.get('q') ?? '').trim().split(/\s+/).filter(Boolean);
  const author = normalize(filters.get('author') ?? '').trim();
  const fields = ['branch', 'form', 'region'];
  const topic = filters.get('topic');
  return works.filter((work) => {
    const name = normalize(work.author ?? '');
    const text = normalize(`${work.title} ${work.description ?? ''}`);
    return (!author || name.includes(author)) &&
      fields.every((field) => !filters.get(field) || work[field] === filters.get(field)) &&
      (!topic || work.topic === topic || work.secondary?.includes(topic)) &&
      terms.every((term) => text.includes(term) || name.includes(term));
  });
}
