import { getCatalog } from '../lib/catalog.mjs';

export function GET() {
  const { works } = getCatalog();
  const catalogue = works.map(({ id, title, author, description, branch, topic, secondary, form, region }) => ({
    id, title, author, description, branch, topic, secondary, form, region,
  }));
  return new Response(JSON.stringify(catalogue), { headers: { 'Content-Type': 'application/json' } });
}
