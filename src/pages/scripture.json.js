import { getCatalog } from '../lib/catalog.mjs';

export function GET() {
  const index = Object.create(null);
  getCatalog().works.forEach((work, ordinal) => {
    for (const { book, chapter } of work.references) {
      if (!book) continue;
      const chapters = (index[book] ??= Object.create(null));
      const matches = (chapters[chapter ?? 'any'] ??= []);
      if (matches.at(-1) !== ordinal) matches.push(ordinal);
    }
  });
  return new Response(JSON.stringify(index), { headers: { 'Content-Type': 'application/json' } });
}
