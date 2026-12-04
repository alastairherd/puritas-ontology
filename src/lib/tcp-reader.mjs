const elementNames = new Map([
  ['author', 'p'], ['byline', 'p'], ['castList', 'div'], ['cell', 'td'], ['closer', 'div'],
  ['dateline', 'p'], ['div', 'section'], ['epigraph', 'blockquote'], ['front', 'section'],
  ['head', 'h2'], ['hi', 'em'], ['item', 'li'], ['l', 'div'], ['lb', 'br'], ['lg', 'div'],
  ['note', 'aside'], ['opener', 'div'], ['p', 'p'], ['quote', 'blockquote'], ['row', 'tr'],
  ['signed', 'p'], ['sp', 'div'], ['speaker', 'strong'], ['stage', 'em'], ['table', 'table'],
  ['titlePart', 'p'], ['trailer', 'p'],
]);

function present(node, document) {
  if (node.nodeType === 3 || node.nodeType === 4) return document.createTextNode(node.data);
  if (node.nodeType !== 1) return document.createDocumentFragment();

  const name = node.localName;
  if (name === 'pb' || name === 'gap') {
    const marker = document.createElement('span');
    marker.className = 'tcp-marker';
    const page = node.getAttribute('n');
    marker.textContent = name === 'gap' ? ' […] ' : page ? ` [p. ${page}] ` : '';
    return marker;
  }

  let tag = elementNames.get(name);
  if (/^div[1-7]$/.test(name)) tag = 'section';
  if (name === 'list') tag = node.getAttribute('type') === 'ordered' ? 'ol' : 'ul';

  const result = tag ? document.createElement(tag) : document.createDocumentFragment();
  for (const child of node.childNodes) result.append(present(child, document));
  return result;
}

export function parseTranscription(xml, document) {
  const source = new DOMParser().parseFromString(xml, 'application/xml');
  const text = source.getElementsByTagNameNS('*', 'text')[0];
  if (source.querySelector('parsererror') || !text?.textContent?.trim()) {
    throw new Error('Readable TCP text was not found.');
  }

  const titleStatement = source.getElementsByTagNameNS('*', 'titleStmt')[0];
  const title = titleStatement?.getElementsByTagNameNS('*', 'title')[0]?.textContent?.trim();
  const content = document.createDocumentFragment();
  for (const child of text.childNodes) content.append(present(child, document));
  return { title, content };
}

export async function loadTranscription(tcpId, document) {
  const repo = `textcreationpartnership/${tcpId}`;
  const urls = [
    `https://cdn.jsdelivr.net/gh/${repo}@master/${tcpId}.xml`,
    `https://raw.githubusercontent.com/${repo}/master/${tcpId}.xml`,
  ];
  let failure;
  for (const url of urls) {
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(12000) });
      if (!response.ok) throw new Error(`TCP returned HTTP ${response.status}.`);
      return { ...parseTranscription(await response.text(), document), url };
    } catch (error) {
      failure = error;
    }
  }
  throw failure;
}

function normaliseHeading(heading) {
  return heading.toLowerCase().normalize('NFKD')
    .replace(/\p{Mark}/gu, '')
    .replace(/[ij]/g, 'i')
    .replace(/[uv]/g, 'u')
    .replace(/[^\p{Letter}\p{Number}]+/gu, ' ')
    .trim();
}

export function findHeading(headings, requested) {
  const target = normaliseHeading(requested);
  if (!target) return undefined;

  const choices = Array.from(headings, (element) => [element, normaliseHeading(element.textContent)]);
  const exact = choices.find(([, label]) => label === target);
  if (exact) return exact[0];

  // Some source headings continue beyond the shorter heading used in the catalogue.
  const words = target.split(' ');
  if (words.length < 5) return undefined;
  const beginning = words.slice(0, 5).join(' ');
  return choices.find(([, label]) => label === beginning || label.startsWith(beginning + ' '))?.[0];
}
