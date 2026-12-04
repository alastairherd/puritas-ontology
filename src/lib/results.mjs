import { human, path } from './paths.mjs';

const pageSize = 20;

export async function loadJSON(route) {
  const response = await fetch(path(route));
  if (!response.ok) throw new Error(`Could not load ${route} (${response.status}).`);
  return response.json();
}

export function workResult(work) {
  return {
    title: work.title,
    href: path(`work/${work.id}/`),
    meta: [work.author, human(work.topic), human(work.form)].filter(Boolean).join(' · '),
    description: work.description,
  };
}

function element(tag, content, className) {
  const node = document.createElement(tag);
  node.textContent = content;
  if (className) node.className = className;
  return node;
}

function resultRow({ title, href, meta, description }) {
  const row = document.createElement('li');
  const heading = document.createElement('h3');
  const link = element('a', title);
  link.href = href;
  heading.append(link);
  row.append(heading);
  if (meta) row.append(element('p', meta, 'work-meta'));
  if (description) row.append(element('p', description));
  return row;
}

export function showError(message) {
  const status = document.querySelector('[data-status]');
  document.querySelector('[data-results]').replaceChildren();
  document.querySelector('[data-pager]').replaceChildren();
  status.textContent = message;
}

export async function showResults(total, getPage, params, route) {
  const status = document.querySelector('[data-status]');
  const list = document.querySelector('[data-results]');
  const pager = document.querySelector('[data-pager]');
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const requested = Number.parseInt(params.get('page') ?? '', 10) || 1;
  const page = Math.max(1, Math.min(pages, requested));
  const offset = (page - 1) * pageSize;
  const results = await getPage(offset, offset + pageSize);

  list.replaceChildren(...results.map(resultRow));
  status.textContent = total
    ? `Showing ${(offset + 1).toLocaleString()}–${(offset + results.length).toLocaleString()} of ${total.toLocaleString()} ${total === 1 ? 'result' : 'results'}`
    : 'No results found.';
  pager.replaceChildren();

  for (const [label, target] of [['Previous page', page - 1], ['Next page', page + 1]]) {
    if (target < 1 || target > pages) continue;
    const link = element('a', label, 'button button-outline');
    const query = new URLSearchParams(params);
    query.set('page', String(target));
    link.href = path(route, Object.fromEntries(query));
    pager.append(link);
  }
}
