import { getCatalog } from '../lib/catalog.mjs';

export function GET() {
  const { works } = getCatalog();
  const catalogue = works.map(({ id, title, author, description, words, year, branch, topic, secondary, form, region, opponent_facets }) => ({
    id, title, author, description, words, year, branch, topic, secondary, form, region, opponents: opponent_facets,
  }));
  return new Response(JSON.stringify(catalogue), { headers: { 'Content-Type': 'application/json' } });
}
