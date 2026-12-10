import { human, path } from './paths.mjs';
import { loadJSON } from './results.mjs';
import { normalize } from './search.mjs';
import { BRANCH_COLORS, COLOR_MODES, layoutLibrary, legendEntries, workColor } from './treemap.mjs';

function formatWords(words) {
  const n = Number(words) || 0;
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M words`;
  if (n >= 10_000) return `${Math.round(n / 1000)}k words`;
  if (n >= 1_000) return `${(n / 1000).toFixed(1)}k words`;
  return `${n.toLocaleString('en-GB')} words`;
}

function relativeLuminance(hex) {
  const clean = hex.startsWith('#') ? hex.slice(1) : hex;
  const r = Number.parseInt(clean.slice(0, 2), 16) / 255;
  const g = Number.parseInt(clean.slice(2, 4), 16) / 255;
  const b = Number.parseInt(clean.slice(4, 6), 16) / 255;
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function darkenHex(hex, factor = 0.65) {
  const clean = hex.startsWith('#') ? hex.slice(1) : hex;
  const r = Math.max(0, Math.round(Number.parseInt(clean.slice(0, 2), 16) * factor));
  const g = Math.max(0, Math.round(Number.parseInt(clean.slice(2, 4), 16) * factor));
  const b = Math.max(0, Math.round(Number.parseInt(clean.slice(4, 6), 16) * factor));
  return `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`;
}

function fitText(ctx, text, maxWidth) {
  if (!text || maxWidth <= 8) return '';
  if (ctx.measureText(text).width <= maxWidth) return text;
  const ellipsis = '…';
  let lo = 0;
  let hi = text.length;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (ctx.measureText(text.slice(0, mid) + ellipsis).width <= maxWidth) lo = mid;
    else hi = mid - 1;
  }
  return lo > 0 ? text.slice(0, lo).trimEnd() + ellipsis : '';
}

function wrapText(ctx, text, maxWidth, maxLines) {
  const words = (text || '').trim().split(/\s+/).filter(Boolean);
  if (!words.length || maxWidth <= 12 || maxLines < 1) return [];
  const lines = [];
  let current = '';
  for (let i = 0; i < words.length; i += 1) {
    const candidate = current ? `${current} ${words[i]}` : words[i];
    if (ctx.measureText(candidate).width <= maxWidth) {
      current = candidate;
    } else if (!current) {
      lines.push(fitText(ctx, words[i], maxWidth));
      if (lines.length === maxLines) return lines;
    } else {
      lines.push(current);
      if (lines.length === maxLines) {
        lines[maxLines - 1] = fitText(ctx, `${lines[maxLines - 1]} ${words.slice(i).join(' ')}`, maxWidth);
        return lines;
      }
      current = words[i];
    }
  }
  if (current) lines.push(current);
  return lines.slice(0, maxLines);
}

function createHatchPattern(ctx) {
  const tile = document.createElement('canvas');
  tile.width = 8;
  tile.height = 8;
  const tctx = tile.getContext('2d');
  tctx.strokeStyle = 'rgba(246, 243, 235, 0.32)';
  tctx.lineWidth = 1;
  tctx.beginPath();
  tctx.moveTo(-2, 6);
  tctx.lineTo(6, -2);
  tctx.moveTo(2, 10);
  tctx.lineTo(10, 2);
  tctx.stroke();
  return ctx.createPattern(tile, 'repeat');
}

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

export async function initLibraryMap() {
  const metaNode = document.getElementById('map-meta');
  const stage = document.querySelector('[data-map-stage]');
  const canvas = document.querySelector('[data-map-canvas]');
  if (!metaNode || !stage || !canvas) return;

  const meta = JSON.parse(metaNode.textContent || '{}');
  const branches = meta.branches || [];
  const topics = meta.topics || [];
  const branchMap = new Map(branches.map((b) => [b.id, b]));
  const topicMap = new Map(topics.map((t) => [t.id, t]));

  const formEl = document.querySelector('[data-map-controls]');
  const findInput = formEl.querySelector('[name="q"]');
  const colorSelect = formEl.querySelector('[name="color"]');
  const formSelect = formEl.querySelector('[name="form"]');
  const regionSelect = formEl.querySelector('[name="region"]');
  const opponentSelect = formEl.querySelector('[name="opponent"]');
  const secondaryCheckbox = formEl.querySelector('[name="secondary"]');
  const resetBtn = formEl.querySelector('[data-map-reset]');

  const breadcrumbEl = document.querySelector('[data-map-breadcrumb]');
  const statsEl = document.querySelector('[data-map-stats]');
  const findStatusEl = document.querySelector('[data-map-find-status]');
  const browseLinkEl = document.querySelector('[data-map-browse-link]');
  const legendEl = document.querySelector('[data-map-legend]');
  const tooltipEl = document.querySelector('[data-map-tooltip]');
  const selectionEl = document.querySelector('[data-map-selection]');
  const drawerEl = document.querySelector('[data-map-drawer]');
  const drawerSummaryEl = document.querySelector('[data-map-drawer-summary]');
  const drawerListEl = document.querySelector('[data-map-drawer-list]');
  const statusEl = document.querySelector('[data-map-status]');

  const ctx = canvas.getContext('2d');
  const hatchPattern = createHatchPattern(ctx);
  const finePointer = window.matchMedia('(pointer: fine)');

  let allWorks = [];
  let layout = { branchRects: [], topicRects: [], workRects: [], stats: { uniqueWorks: 0, placements: 0, secondaryPlacements: 0, words: 0 } };
  let hovered = null;
  let selectedTile = null;
  let width = 0;
  let height = 0;
  let dpr = 1;
  let findTimer = 0;

  const state = {
    branch: '',
    topic: '',
    color: 'branch',
    form: '',
    region: '',
    opponent: '',
    secondary: false,
    q: '',
  };

  function readStateFromURL() {
    const params = new URLSearchParams(location.search);
    const topicParam = params.get('topic') || '';
    const branchParam = params.get('branch') || '';
    const topicMeta = topicMap.get(topicParam);
    state.topic = topicMeta ? topicParam : '';
    state.branch = topicMeta ? topicMeta.branch : (branchMap.has(branchParam) ? branchParam : '');
    const colorParam = params.get('color') || 'branch';
    state.color = COLOR_MODES.includes(colorParam) ? colorParam : 'branch';
    state.form = params.get('form') || '';
    state.region = params.get('region') || '';
    state.opponent = params.get('opponent') || '';
    state.secondary = params.get('secondary') === '1';
    state.q = (params.get('q') || '').slice(0, 240);
  }

  function syncControls() {
    findInput.value = state.q;
    colorSelect.value = state.color;
    formSelect.value = state.form;
    regionSelect.value = state.region;
    opponentSelect.value = state.opponent;
    secondaryCheckbox.checked = state.secondary;
  }

  function syncURL(push = false) {
    const params = new URLSearchParams();
    if (state.topic) params.set('topic', state.topic);
    else if (state.branch) params.set('branch', state.branch);
    if (state.color !== 'branch') params.set('color', state.color);
    if (state.form) params.set('form', state.form);
    if (state.region) params.set('region', state.region);
    if (state.opponent) params.set('opponent', state.opponent);
    if (state.secondary) params.set('secondary', '1');
    if (state.q.trim()) params.set('q', state.q.trim());

    const query = params.toString();
    const targetUrl = query ? `${location.pathname}?${query}` : location.pathname;
    if (push) history.pushState(null, '', targetUrl);
    else history.replaceState(null, '', targetUrl);
  }

  function getZoom() {
    if (state.topic) return { level: 'concept', branchId: state.branch, topicId: state.topic };
    if (state.branch) return { level: 'branch', branchId: state.branch };
    return { level: 'all' };
  }

  function setZoom({ branch = '', topic = '' }, push = true) {
    if (topic && topicMap.has(topic)) {
      state.topic = topic;
      state.branch = topicMap.get(topic).branch;
    } else if (branch && branchMap.has(branch)) {
      state.topic = '';
      state.branch = branch;
    } else {
      state.topic = '';
      state.branch = '';
    }
    hovered = null;
    selectedTile = null;
    hideTooltip();
    updateSelectionBar();
    syncURL(push);
    recompute();
  }

  function filterWorks() {
    return allWorks.filter((work) => {
      if (state.form && work.form !== state.form) return false;
      if (state.region && work.region !== state.region) return false;
      if (state.opponent === '__any__') {
        if (!Array.isArray(work.opponents) || !work.opponents.length) return false;
      } else if (state.opponent) {
        if (!Array.isArray(work.opponents) || !work.opponents.includes(state.opponent)) return false;
      }
      return true;
    });
  }

  function matchSet(workRects) {
    const terms = normalize(state.q).trim().split(/\s+/).filter(Boolean);
    if (!terms.length) return null;
    const matchedIds = new Set();
    const matchedTopics = new Set();
    for (let i = 0; i < workRects.length; i += 1) {
      const tile = workRects[i];
      const w = tile.work;
      if (!w._haystack) {
        w._haystack = normalize(
          `${w.title} ${w.author || ''} ${w.description || ''} ${human(w.topic)} ${human(w.form)} ${(w.opponents || []).map(human).join(' ')}`,
        );
      }
      if (terms.every((t) => w._haystack.includes(t))) {
        matchedIds.add(w.id);
        matchedTopics.add(tile.topicId);
      }
    }
    return { matchedIds, matchedTopics, active: true };
  }

  function updateBreadcrumb() {
    breadcrumbEl.replaceChildren();
    const zoom = getZoom();

    const makeCrumb = (label, onClick, isCurrent) => {
      if (isCurrent) {
        const span = el('span', label, 'map-crumb-current');
        span.setAttribute('aria-current', 'location');
        return span;
      }
      const btn = el('button', label, 'map-crumb-btn');
      btn.type = 'button';
      btn.addEventListener('click', onClick);
      return btn;
    };

    breadcrumbEl.append(makeCrumb('All branches', () => setZoom({}), zoom.level === 'all'));
    if (zoom.branchId) {
      breadcrumbEl.append(el('span', '›', 'map-crumb-sep'));
      const bLabel = branchMap.get(zoom.branchId)?.label ?? human(zoom.branchId);
      breadcrumbEl.append(makeCrumb(bLabel, () => setZoom({ branch: zoom.branchId }), zoom.level === 'branch'));
    }
    if (zoom.topicId) {
      breadcrumbEl.append(el('span', '›', 'map-crumb-sep'));
      breadcrumbEl.append(makeCrumb(human(zoom.topicId), () => {}, true));
    }
    if (zoom.level !== 'all') {
      const outBtn = el('button', 'Zoom out', 'button button-outline map-zoom-out');
      outBtn.type = 'button';
      outBtn.addEventListener('click', () => {
        if (zoom.level === 'concept') setZoom({ branch: zoom.branchId });
        else setZoom({});
      });
      breadcrumbEl.append(outBtn);
    }
  }

  function updateBrowseLink() {
    const query = {};
    if (state.topic) query.topic = state.topic;
    else if (state.branch) query.branch = state.branch;
    if (state.form) query.form = state.form;
    if (state.region) query.region = state.region;
    if (state.q.trim()) query.q = state.q.trim();
    browseLinkEl.href = path('browse/', query);
  }

  function updateLegend() {
    legendEl.replaceChildren();
    const entries = legendEntries(state.color, branches, layout.workRects);
    for (const entry of entries) {
      const interactive = state.color === 'branch' || state.color === 'region';
      const node = document.createElement(interactive ? 'button' : 'span');
      node.className = 'map-legend-item';
      if (interactive) {
        node.type = 'button';
        const isActive = (state.color === 'branch' && state.branch === entry.key && !state.topic)
          || (state.color === 'region' && state.region === entry.key);
        if (isActive) node.classList.add('is-active');
        node.addEventListener('click', () => {
          if (state.color === 'branch') {
            if (state.branch === entry.key && !state.topic) setZoom({});
            else setZoom({ branch: entry.key });
          } else if (state.color === 'region') {
            state.region = state.region === entry.key ? '' : entry.key;
            regionSelect.value = state.region;
            syncURL(false);
            recompute();
          }
        });
      }
      const swatch = el('span', '', 'map-legend-swatch');
      swatch.style.backgroundColor = entry.color;
      const text = el('span', `${entry.label} (${entry.works.toLocaleString('en-GB')})`);
      node.append(swatch, text);
      legendEl.append(node);
    }
  }

  function updateDrawer(matches) {
    drawerListEl.replaceChildren();
    const byId = new Map();
    for (let i = 0; i < layout.workRects.length; i += 1) {
      const tile = layout.workRects[i];
      if (matches && !matches.matchedIds.has(tile.work.id)) continue;
      if (!byId.has(tile.work.id)) {
        byId.set(tile.work.id, tile.work);
      }
    }
    const list = [...byId.values()].sort((a, b) => (b.words ?? 0) - (a.words ?? 0));
    const cap = matches ? 100 : 50;
    const shown = list.slice(0, cap);

    if (matches) {
      drawerSummaryEl.textContent = list.length > cap
        ? `Matching works (${list.length.toLocaleString('en-GB')}, showing largest ${cap})`
        : `Matching works (${list.length.toLocaleString('en-GB')})`;
    } else {
      drawerSummaryEl.textContent = list.length > cap
        ? `Largest works in this view (top ${cap} of ${list.length.toLocaleString('en-GB')})`
        : `Works in this view (${list.length.toLocaleString('en-GB')})`;
    }

    for (const work of shown) {
      const li = document.createElement('li');
      const h3 = document.createElement('h3');
      const link = el('a', work.title);
      link.href = path(`work/${work.id}/`);
      h3.append(link);
      const metaParts = [
        work.author,
        work.year ? String(work.year) : null,
        human(work.topic),
        human(work.form),
        work.words ? formatWords(work.words) : null,
      ].filter(Boolean);
      li.append(h3, el('p', metaParts.join(' · '), 'work-meta'));
      if (work.description) li.append(el('p', work.description));
      drawerListEl.append(li);
    }
    drawerEl.hidden = list.length === 0;
  }

  function updateStats(matches) {
    const { uniqueWorks, secondaryPlacements, words } = layout.stats;
    const parts = [
      `${uniqueWorks.toLocaleString('en-GB')} ${uniqueWorks === 1 ? 'work' : 'works'}`,
      formatWords(words),
    ];
    if (state.secondary && secondaryPlacements > 0) {
      parts.push(`${secondaryPlacements.toLocaleString('en-GB')} secondary placements`);
    }
    statsEl.textContent = parts.join(' · ');

    if (matches) {
      const count = matches.matchedIds.size;
      const subjCount = matches.matchedTopics.size;
      findStatusEl.textContent = count
        ? `${count.toLocaleString('en-GB')} matching ${count === 1 ? 'work' : 'works'} across ${subjCount} ${subjCount === 1 ? 'subject' : 'subjects'}`
        : 'No matching works in this view.';
      findStatusEl.hidden = false;
    } else {
      findStatusEl.textContent = '';
      findStatusEl.hidden = true;
    }
  }

  function draw(matches) {
    if (!width || !height) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = '#eeeadf';
    ctx.fillRect(0, 0, width, height);

    const zoom = getZoom();
    if (!layout.workRects.length) {
      ctx.fillStyle = '#585f54';
      ctx.font = '600 15px "Segoe UI", system-ui, sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('No works match the selected filters.', width / 2, height / 2);
      return;
    }

    // Draw work rectangles
    for (let i = 0; i < layout.workRects.length; i += 1) {
      const tile = layout.workRects[i];
      if (tile.w < 0.35 || tile.h < 0.35) continue;
      const isMatch = !matches || matches.matchedIds.has(tile.work.id);
      const baseAlpha = tile.secondary ? 0.42 : 1;
      const alpha = isMatch ? baseAlpha : Math.min(baseAlpha, 0.16);
      const fill = workColor(tile.work, state.color, tile.work.id);

      ctx.globalAlpha = alpha;
      ctx.fillStyle = fill;
      ctx.fillRect(tile.x, tile.y, tile.w, tile.h);

      if (tile.secondary && hatchPattern) {
        ctx.fillStyle = hatchPattern;
        ctx.fillRect(tile.x, tile.y, tile.w, tile.h);
      }

      if (tile.w >= 5 && tile.h >= 5) {
        ctx.strokeStyle = 'rgba(246, 243, 235, 0.45)';
        ctx.lineWidth = 0.75;
        ctx.strokeRect(tile.x + 0.375, tile.y + 0.375, Math.max(0, tile.w - 0.75), Math.max(0, tile.h - 0.75));
      }

      // Labels inside large enough work tiles
      if ((zoom.level === 'concept' && tile.w >= 54 && tile.h >= 28) || (zoom.level !== 'concept' && tile.w >= 64 && tile.h >= 22)) {
        ctx.save();
        ctx.beginPath();
        ctx.rect(tile.x + 2, tile.y + 2, Math.max(0, tile.w - 4), Math.max(0, tile.h - 4));
        ctx.clip();

        const lightText = relativeLuminance(fill) < 0.34;
        ctx.fillStyle = lightText ? '#fdfaf2' : '#1b2620';
        ctx.textAlign = 'left';
        ctx.textBaseline = 'top';

        const padX = tile.w >= 110 ? 7 : 5;
        const padY = tile.h >= 54 ? 6 : 4;
        const textW = tile.w - padX * 2;

        if (zoom.level === 'concept') {
          ctx.font = tile.w >= 140 && tile.h >= 68
            ? '600 13px Charter, Georgia, serif'
            : '600 11.5px "Segoe UI", system-ui, sans-serif';
          const maxLines = tile.h >= 82 ? 3 : (tile.h >= 48 ? 2 : 1);
          const lines = wrapText(ctx, tile.work.title, textW, maxLines);
          const lineH = tile.w >= 140 && tile.h >= 68 ? 16 : 14;
          let cy = tile.y + padY;
          for (const line of lines) {
            ctx.fillText(line, tile.x + padX, cy);
            cy += lineH;
          }
          if (tile.w >= 80 && cy + 14 <= tile.y + tile.h - 3) {
            ctx.globalAlpha = alpha * 0.86;
            ctx.font = '500 10.5px "Segoe UI", system-ui, sans-serif';
            const sub = [tile.work.author, tile.work.words ? formatWords(tile.work.words) : null].filter(Boolean).join(' · ');
            const fittedSub = fitText(ctx, sub, textW);
            if (fittedSub) ctx.fillText(fittedSub, tile.x + padX, cy + 2);
          }
        } else {
          ctx.font = '600 11px "Segoe UI", system-ui, sans-serif';
          const titleLine = fitText(ctx, tile.work.title, textW);
          if (titleLine) ctx.fillText(titleLine, tile.x + padX, tile.y + padY);
          if (tile.w >= 86 && tile.h >= 38 && tile.work.author) {
            ctx.globalAlpha = alpha * 0.84;
            ctx.font = '500 10px "Segoe UI", system-ui, sans-serif';
            const authLine = fitText(ctx, tile.work.author, textW);
            if (authLine) ctx.fillText(authLine, tile.x + padX, tile.y + padY + 14);
          }
        }
        ctx.restore();
      }

      if (matches && isMatch) {
        ctx.globalAlpha = 1;
        if (tile.w >= 4 && tile.h >= 4) {
          ctx.strokeStyle = '#253029';
          ctx.lineWidth = 2;
          ctx.strokeRect(tile.x + 1, tile.y + 1, Math.max(0, tile.w - 2), Math.max(0, tile.h - 2));
          ctx.strokeStyle = '#f5c56b';
          ctx.lineWidth = 1.5;
          ctx.strokeRect(tile.x + 2, tile.y + 2, Math.max(0, tile.w - 4), Math.max(0, tile.h - 4));
        } else {
          const mw = Math.max(3, tile.w);
          const mh = Math.max(3, tile.h);
          ctx.fillStyle = '#f5c56b';
          ctx.fillRect(tile.x, tile.y, mw, mh);
          ctx.strokeStyle = '#253029';
          ctx.lineWidth = 1;
          ctx.strokeRect(tile.x, tile.y, mw, mh);
        }
      }
    }

    ctx.globalAlpha = 1;

    // Topic headers and frames
    for (let i = 0; i < layout.topicRects.length; i += 1) {
      const tr = layout.topicRects[i];
      if (tr.headerH > 0) {
        ctx.fillStyle = '#e7e1d1';
        ctx.fillRect(tr.x, tr.y, tr.w, tr.headerH);
        ctx.strokeStyle = '#c8c0ae';
        ctx.lineWidth = 1;
        ctx.strokeRect(tr.x + 0.5, tr.y + 0.5, Math.max(0, tr.w - 1), Math.max(0, tr.h - 1));

        ctx.fillStyle = '#253029';
        ctx.font = zoom.level === 'branch'
          ? '650 11.5px "Segoe UI", system-ui, sans-serif'
          : '650 10.5px "Segoe UI", system-ui, sans-serif';
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        const label = zoom.level === 'branch' && tr.w >= 145
          ? `${tr.label} (${tr.works})`
          : tr.label;
        const fitted = fitText(ctx, label, tr.w - 10);
        if (fitted) ctx.fillText(fitted, tr.x + 5, tr.y + tr.headerH / 2 + 0.5);
      } else if (zoom.level !== 'concept' && tr.w >= 8 && tr.h >= 8) {
        ctx.strokeStyle = 'rgba(37, 48, 41, 0.2)';
        ctx.lineWidth = 0.75;
        ctx.strokeRect(tr.x + 0.5, tr.y + 0.5, Math.max(0, tr.w - 1), Math.max(0, tr.h - 1));
      }
    }

    // Branch headers and frames at all level
    if (zoom.level === 'all') {
      for (let i = 0; i < layout.branchRects.length; i += 1) {
        const br = layout.branchRects[i];
        if (br.headerH > 0) {
          const base = BRANCH_COLORS[br.id] ?? '#294638';
          ctx.fillStyle = darkenHex(base, 0.62);
          ctx.fillRect(br.x, br.y, br.w, br.headerH);

          ctx.fillStyle = '#fdf9ef';
          ctx.font = '700 12px "Segoe UI", system-ui, sans-serif';
          ctx.textAlign = 'left';
          ctx.textBaseline = 'middle';
          const text = br.w >= 190 ? `${br.label} · ${formatWords(br.words)}` : br.label;
          const fitted = fitText(ctx, text, br.w - 12);
          if (fitted) ctx.fillText(fitted, br.x + 6, br.y + br.headerH / 2);
        }
        ctx.strokeStyle = '#192c23';
        ctx.lineWidth = 1.25;
        ctx.strokeRect(br.x + 0.625, br.y + 0.625, Math.max(0, br.w - 1.25), Math.max(0, br.h - 1.25));
      }
    }

    // Hover / selection highlight
    if (hovered?.kind === 'work') {
      const t = hovered.tile;
      if (zoom.level !== 'concept') {
        const tr = layout.topicRects.find((item) => item.id === t.topicId);
        if (tr) {
          ctx.strokeStyle = '#a45728';
          ctx.lineWidth = 1.5;
          ctx.strokeRect(tr.x + 0.75, tr.y + 0.75, Math.max(0, tr.w - 1.5), Math.max(0, tr.h - 1.5));
        }
      }
      ctx.strokeStyle = '#192c23';
      ctx.lineWidth = 2.5;
      ctx.strokeRect(t.x + 1, t.y + 1, Math.max(0, t.w - 2), Math.max(0, t.h - 2));
      ctx.strokeStyle = '#fffcf5';
      ctx.lineWidth = 1.5;
      ctx.strokeRect(t.x + 2, t.y + 2, Math.max(0, t.w - 4), Math.max(0, t.h - 4));
    } else if (hovered?.kind === 'topic') {
      const tr = hovered.topicRect;
      ctx.strokeStyle = '#a45728';
      ctx.lineWidth = 2;
      ctx.strokeRect(tr.x + 1, tr.y + 1, Math.max(0, tr.w - 2), Math.max(0, tr.h - 2));
    } else if (hovered?.kind === 'branch') {
      const br = hovered.branchRect;
      ctx.strokeStyle = '#e8bd7b';
      ctx.lineWidth = 2;
      ctx.strokeRect(br.x + 1, br.y + 1, Math.max(0, br.w - 2), Math.max(0, br.h - 2));
    }

    if (selectedTile) {
      const t = layout.workRects.find((item) => item.work.id === selectedTile.work.id && item.topicId === selectedTile.topicId);
      if (t) {
        ctx.strokeStyle = '#a45728';
        ctx.lineWidth = 2.5;
        ctx.strokeRect(t.x + 1.25, t.y + 1.25, Math.max(0, t.w - 2.5), Math.max(0, t.h - 2.5));
      }
    }
  }

  function recompute() {
    const filtered = filterWorks();
    const zoom = getZoom();
    layout = layoutLibrary({
      branches,
      topics,
      works: filtered,
      zoom,
      includeSecondary: state.secondary,
      rect: { x: 0, y: 0, w: width, h: height },
    });
    const matches = matchSet(layout.workRects);
    updateBreadcrumb();
    updateBrowseLink();
    updateStats(matches);
    updateLegend();
    updateDrawer(matches);
    draw(matches);
  }

  function hitTest(px, py) {
    const zoom = getZoom();
    if (zoom.level === 'all') {
      for (let i = 0; i < layout.branchRects.length; i += 1) {
        const br = layout.branchRects[i];
        if (br.headerH > 0 && px >= br.x && px <= br.x + br.w && py >= br.y && py <= br.y + br.headerH) {
          return { kind: 'branch', branchRect: br };
        }
      }
    }
    if (zoom.level !== 'concept') {
      for (let i = 0; i < layout.topicRects.length; i += 1) {
        const tr = layout.topicRects[i];
        if (tr.headerH > 0 && px >= tr.x && px <= tr.x + tr.w && py >= tr.y && py <= tr.y + tr.headerH) {
          return { kind: 'topic', topicRect: tr };
        }
      }
    }
    for (let i = layout.workRects.length - 1; i >= 0; i -= 1) {
      const tile = layout.workRects[i];
      if (px >= tile.x && px <= tile.x + tile.w && py >= tile.y && py <= tile.y + tile.h) {
        return { kind: 'work', tile };
      }
    }
    return null;
  }

  function hideTooltip() {
    tooltipEl.hidden = true;
    tooltipEl.replaceChildren();
  }

  function showTooltip(target, clientX, clientY) {
    tooltipEl.replaceChildren();
    const zoom = getZoom();

    if (target.kind === 'branch') {
      const br = target.branchRect;
      tooltipEl.append(
        el('strong', br.label, 'map-tip-title'),
        el('p', `${br.works.toLocaleString('en-GB')} placements · ${formatWords(br.words)}`, 'map-tip-meta'),
        el('p', `Click to zoom into ${br.label}`, 'map-tip-hint'),
      );
    } else if (target.kind === 'topic') {
      const tr = target.topicRect;
      const bLabel = branchMap.get(tr.branchId)?.label ?? human(tr.branchId);
      tooltipEl.append(
        el('strong', tr.label, 'map-tip-title'),
        el('p', `${bLabel} · ${tr.works.toLocaleString('en-GB')} works · ${formatWords(tr.words)}`, 'map-tip-meta'),
        el('p', `Click to zoom into ${tr.label}`, 'map-tip-hint'),
      );
    } else if (target.kind === 'work') {
      const { work, topicId, secondary } = target.tile;
      const titleLine = work.year ? `${work.title} (${work.year})` : work.title;
      tooltipEl.append(el('strong', titleLine, 'map-tip-title'));

      if (work.author) {
        tooltipEl.append(el('p', work.author, 'map-tip-author'));
      }

      const subjectLine = secondary
        ? `Secondary under ${human(topicId)} · Primary: ${human(work.topic)}`
        : `Subject: ${human(work.topic)}`;
      tooltipEl.append(el('p', subjectLine, 'map-tip-meta'));

      const metaParts = [
        human(work.form),
        work.region && work.region !== 'unclear' ? human(work.region) : null,
        work.words ? `${work.words.toLocaleString('en-GB')} words` : null,
      ].filter(Boolean);
      if (metaParts.length) {
        tooltipEl.append(el('p', metaParts.join(' · '), 'map-tip-meta'));
      }
      if (Array.isArray(work.opponents) && work.opponents.length) {
        tooltipEl.append(el('p', `Against: ${work.opponents.map(human).join(', ')}`, 'map-tip-meta'));
      }
      if (typeof work.devotional === 'number') {
        const devLabel = work.devotional < 0.75 ? 'Scholastic' : work.devotional < 1.5 ? 'Doctrinal' : work.devotional < 2.25 ? 'Pastoral' : 'Warm devotional';
        const polLabel = work.polemical < 0.75 ? 'Irenic' : work.polemical < 1.5 ? 'Corrective' : work.polemical < 2.25 ? 'Controversial' : 'Sharp polemic';
        const exeLabel = work.exegetical < 0.75 ? 'Topical' : work.exegetical < 1.5 ? 'Proof-texted' : work.exegetical < 2.25 ? 'Expository' : 'Commentary';
        tooltipEl.append(el('p', `Style: ${devLabel} · ${polLabel} · ${exeLabel}`, 'map-tip-meta'));
      }
      if (work.description) {
        tooltipEl.append(el('p', work.description, 'map-tip-desc'));
      }
      const hint = zoom.level === 'concept'
        ? 'Click to open work'
        : `Click to zoom into ${human(topicId)} · Ctrl/⌘-click to open`;
      tooltipEl.append(el('p', hint, 'map-tip-hint'));
    }

    tooltipEl.hidden = false;
    const tipRect = tooltipEl.getBoundingClientRect();
    const pad = 14;
    let left = clientX + pad;
    let top = clientY + pad;
    if (left + tipRect.width > window.innerWidth - 10) {
      left = Math.max(10, clientX - tipRect.width - pad);
    }
    if (top + tipRect.height > window.innerHeight - 10) {
      top = Math.max(10, clientY - tipRect.height - pad);
    }
    tooltipEl.style.left = `${left}px`;
    tooltipEl.style.top = `${top}px`;
  }

  function updateSelectionBar() {
    selectionEl.replaceChildren();
    if (!selectedTile) {
      selectionEl.hidden = true;
      return;
    }
    const { work } = selectedTile;
    const info = el('div', '', 'map-selection-info');
    info.append(el('strong', work.title));
    const sub = [work.author, work.year, human(work.form), work.words ? formatWords(work.words) : null].filter(Boolean).join(' · ');
    if (sub) info.append(el('span', sub));
    const open = el('a', 'Open work →', 'button');
    open.href = path(`work/${work.id}/`);
    selectionEl.append(info, open);
    selectionEl.hidden = false;
  }

  canvas.addEventListener('mousemove', (event) => {
    if (!finePointer.matches) return;
    const box = canvas.getBoundingClientRect();
    const px = event.clientX - box.left;
    const py = event.clientY - box.top;
    const hit = hitTest(px, py);
    const prevKey = hovered?.kind === 'work'
      ? `${hovered.tile.topicId}:${hovered.tile.work.id}`
      : hovered?.kind === 'topic'
        ? `t:${hovered.topicRect.id}`
        : hovered?.kind === 'branch'
          ? `b:${hovered.branchRect.id}`
          : '';
    const nextKey = hit?.kind === 'work'
      ? `${hit.tile.topicId}:${hit.tile.work.id}`
      : hit?.kind === 'topic'
        ? `t:${hit.topicRect.id}`
        : hit?.kind === 'branch'
          ? `b:${hit.branchRect.id}`
          : '';

    hovered = hit;
    canvas.style.cursor = hit ? 'pointer' : 'default';
    if (hit) {
      showTooltip(hit, event.clientX, event.clientY);
    } else {
      hideTooltip();
    }
    if (prevKey !== nextKey) {
      draw(matchSet(layout.workRects));
    }
  });

  canvas.addEventListener('mouseleave', () => {
    if (hovered) {
      hovered = null;
      canvas.style.cursor = 'default';
      hideTooltip();
      draw(matchSet(layout.workRects));
    }
  });

  canvas.addEventListener('click', (event) => {
    const box = canvas.getBoundingClientRect();
    const px = event.clientX - box.left;
    const py = event.clientY - box.top;
    const hit = hitTest(px, py);
    if (!hit) return;

    const zoom = getZoom();
    if (hit.kind === 'branch') {
      setZoom({ branch: hit.branchRect.id });
      return;
    }
    if (hit.kind === 'topic') {
      setZoom({ branch: hit.topicRect.branchId, topic: hit.topicRect.id });
      return;
    }

    const tile = hit.tile;
    if (event.metaKey || event.ctrlKey) {
      window.open(path(`work/${tile.work.id}/`), '_blank', 'noopener');
      return;
    }
    if (zoom.level !== 'concept') {
      setZoom({ branch: tile.branchId, topic: tile.topicId });
      return;
    }
    if (finePointer.matches) {
      location.href = path(`work/${tile.work.id}/`);
      return;
    }
    if (selectedTile && selectedTile.work.id === tile.work.id && selectedTile.topicId === tile.topicId) {
      location.href = path(`work/${tile.work.id}/`);
    } else {
      selectedTile = tile;
      updateSelectionBar();
      draw(matchSet(layout.workRects));
    }
  });

  window.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape') return;
    if (event.target instanceof HTMLInputElement || event.target instanceof HTMLSelectElement) return;
    const zoom = getZoom();
    if (zoom.level === 'concept') setZoom({ branch: zoom.branchId });
    else if (zoom.level === 'branch') setZoom({});
  });

  window.addEventListener('popstate', () => {
    readStateFromURL();
    syncControls();
    hovered = null;
    selectedTile = null;
    hideTooltip();
    updateSelectionBar();
    recompute();
  });

  findInput.addEventListener('input', () => {
    window.clearTimeout(findTimer);
    findTimer = window.setTimeout(() => {
      state.q = findInput.value;
      syncURL(false);
      const matches = matchSet(layout.workRects);
      updateBrowseLink();
      updateStats(matches);
      updateDrawer(matches);
      draw(matches);
    }, 80);
  });

  colorSelect.addEventListener('change', () => {
    state.color = colorSelect.value;
    syncURL(false);
    updateLegend();
    draw(matchSet(layout.workRects));
  });

  formSelect.addEventListener('change', () => {
    state.form = formSelect.value;
    syncURL(false);
    recompute();
  });

  regionSelect.addEventListener('change', () => {
    state.region = regionSelect.value;
    syncURL(false);
    recompute();
  });

  opponentSelect.addEventListener('change', () => {
    state.opponent = opponentSelect.value;
    syncURL(false);
    recompute();
  });

  secondaryCheckbox.addEventListener('change', () => {
    state.secondary = secondaryCheckbox.checked;
    syncURL(false);
    recompute();
  });

  resetBtn.addEventListener('click', () => {
    state.branch = '';
    state.topic = '';
    state.color = 'branch';
    state.form = '';
    state.region = '';
    state.opponent = '';
    state.secondary = false;
    state.q = '';
    hovered = null;
    selectedTile = null;
    hideTooltip();
    updateSelectionBar();
    syncControls();
    syncURL(true);
    recompute();
  });

  formEl.addEventListener('submit', (event) => event.preventDefault());

  const resize = () => {
    const rect = stage.getBoundingClientRect();
    width = Math.max(1, Math.floor(rect.width));
    height = Math.max(1, Math.floor(rect.height));
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(width * dpr);
    canvas.height = Math.round(height * dpr);
    canvas.style.width = `${width}px`;
    canvas.style.height = `${height}px`;
    if (allWorks.length) recompute();
  };

  new ResizeObserver(resize).observe(stage);

  readStateFromURL();
  syncControls();
  resize();

  try {
    statusEl.textContent = 'Loading catalogue…';
    allWorks = await loadJSON('catalogue.json');
    statusEl.textContent = '';
    statusEl.hidden = true;
    recompute();
  } catch (error) {
    console.error(error);
    statusEl.textContent = 'The library catalogue could not be loaded. Reload the page to try again.';
    statusEl.hidden = false;
  }
}
