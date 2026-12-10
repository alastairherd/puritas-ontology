export const COLOR_MODES = ['branch', 'form', 'region', 'date', 'devotional', 'polemical'];

export const BRANCH_COLORS = {
  scripture_god: '#35536b',
  christ_salvation: '#2c5a45',
  christian_life: '#9e6c2b',
  last_things: '#6e435d',
  church: '#934436',
  church_state: '#2f6c6d',
  history: '#7a5a3a',
  learning_other: '#5f6f46',
};

const FORM_GROUPS = {
  treatise: { key: 'treatise', label: 'Treatise', color: '#2c5a45', order: 0 },
  sermon: { key: 'sermon', label: 'Sermon', color: '#35536b', order: 1 },
  sermon_collection: { key: 'sermon', label: 'Sermon', color: '#35536b', order: 1 },
  occasional_sermon: { key: 'sermon', label: 'Sermon', color: '#35536b', order: 1 },
  funeral_sermon: { key: 'sermon', label: 'Sermon', color: '#35536b', order: 1 },
  controversial_tract: { key: 'controversial_tract', label: 'Controversial tract', color: '#934436', order: 2 },
  commentary: { key: 'commentary', label: 'Commentary', color: '#9e6c2b', order: 3 },
  catechism: { key: 'catechism_devotion', label: 'Catechism & devotion', color: '#2f6c6d', order: 4 },
  devotional_manual: { key: 'catechism_devotion', label: 'Catechism & devotion', color: '#2f6c6d', order: 4 },
  political_tract: { key: 'political_history_lives', label: 'Political, history & lives', color: '#6e435d', order: 5 },
  history_narrative: { key: 'political_history_lives', label: 'Political, history & lives', color: '#6e435d', order: 5 },
  biography: { key: 'political_history_lives', label: 'Political, history & lives', color: '#6e435d', order: 5 },
  letter_or_news: { key: 'political_history_lives', label: 'Political, history & lives', color: '#6e435d', order: 5 },
  collected_works: { key: 'collected_works', label: 'Collected works', color: '#7a5a3a', order: 6 },
  poetry: { key: 'poetry_other', label: 'Poetry & other', color: '#6d7362', order: 7 },
  satire_jest: { key: 'poetry_other', label: 'Poetry & other', color: '#6d7362', order: 7 },
  other_form: { key: 'poetry_other', label: 'Poetry & other', color: '#6d7362', order: 7 },
};
const FORM_FALLBACK = FORM_GROUPS.other_form;

const REGION_BUCKETS = {
  england: { key: 'england', label: 'England', color: '#2e5c47', order: 0 },
  new_england: { key: 'new_england', label: 'New England', color: '#345778', order: 1 },
  scotland: { key: 'scotland', label: 'Scotland', color: '#6d4567', order: 2 },
  continent: { key: 'continent', label: 'Continent', color: '#a6712c', order: 3 },
  ireland: { key: 'ireland', label: 'Ireland', color: '#2d7068', order: 4 },
  unclear: { key: 'unclear', label: 'Unclear', color: '#8b8779', order: 5 },
};

const DATE_BUCKETS = [
  { key: 'pre_1600', label: 'Before 1600', color: '#8d3f35', order: 0, match: (y) => y < 1600 },
  { key: '1600_1639', label: '1600–1639', color: '#b0722d', order: 1, match: (y) => y >= 1600 && y <= 1639 },
  { key: '1640_1659', label: '1640–1659', color: '#6d843c', order: 2, match: (y) => y >= 1640 && y <= 1659 },
  { key: '1660_1688', label: '1660–1688', color: '#2f6d6b', order: 3, match: (y) => y >= 1660 && y <= 1688 },
  { key: '1689_1799', label: '1689–1799', color: '#344d73', order: 4, match: (y) => y >= 1689 },
];
const DATE_UNDATED = { key: 'undated', label: 'Undated', color: '#9b9688', order: 5 };

const DEVOTIONAL_BUCKETS = [
  { key: 'scholastic', label: 'Scholastic / technical', color: '#6e435d', order: 0, match: (v) => v < 0.75 },
  { key: 'doctrinal', label: 'Doctrinal', color: '#35536b', order: 1, match: (v) => v < 1.5 },
  { key: 'pastoral', label: 'Pastoral', color: '#2c5a45', order: 2, match: (v) => v < 2.25 },
  { key: 'devotional', label: 'Warm devotional', color: '#9e6c2b', order: 3, match: (v) => v >= 2.25 },
];
const POLEMICAL_BUCKETS = [
  { key: 'irenic', label: 'Irenic / instructive', color: '#2f6c6d', order: 0, match: (v) => v < 0.75 },
  { key: 'corrective', label: 'Mildly corrective', color: '#5f6f46', order: 1, match: (v) => v < 1.5 },
  { key: 'controversial', label: 'Controversial', color: '#b0722d', order: 2, match: (v) => v < 2.25 },
  { key: 'sharp_polemic', label: 'Sharp polemic', color: '#934436', order: 3, match: (v) => v >= 2.25 },
];
const PROFILE_UNSCORED = { key: 'unscored', label: 'Unscored', color: '#9b9688', order: 4 };

function humanize(value) {
  return value?.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase()) ?? '';
}

function hashSeed(input) {
  const str = String(input ?? '');
  let h = 2166136261;
  for (let i = 0; i < str.length; i += 1) {
    h ^= str.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return (h >>> 0) / 4294967295;
}

function shadeHex(hex, factor) {
  const clean = hex.startsWith('#') ? hex.slice(1) : hex;
  const r = Math.min(255, Math.max(0, Math.round(Number.parseInt(clean.slice(0, 2), 16) * factor)));
  const g = Math.min(255, Math.max(0, Math.round(Number.parseInt(clean.slice(2, 4), 16) * factor)));
  const b = Math.min(255, Math.max(0, Math.round(Number.parseInt(clean.slice(4, 6), 16) * factor)));
  return `#${r.toString(16).padStart(2, '0')}${g.toString(16).padStart(2, '0')}${b.toString(16).padStart(2, '0')}`;
}

export function colorBucket(work, mode, branchById = new Map()) {
  if (mode === 'form') {
    return FORM_GROUPS[work.form] ?? FORM_FALLBACK;
  }
  if (mode === 'region') {
    return REGION_BUCKETS[work.region] ?? REGION_BUCKETS.unclear;
  }
  if (mode === 'date') {
    const y = work.year;
    if (typeof y === 'number' && Number.isFinite(y)) {
      return DATE_BUCKETS.find((bucket) => bucket.match(y)) ?? DATE_UNDATED;
    }
    return DATE_UNDATED;
  }
  if (mode === 'devotional') {
    const v = work.devotional;
    if (typeof v === 'number' && Number.isFinite(v)) {
      return DEVOTIONAL_BUCKETS.find((bucket) => bucket.match(v)) ?? PROFILE_UNSCORED;
    }
    return PROFILE_UNSCORED;
  }
  if (mode === 'polemical') {
    const v = work.polemical;
    if (typeof v === 'number' && Number.isFinite(v)) {
      return POLEMICAL_BUCKETS.find((bucket) => bucket.match(v)) ?? PROFILE_UNSCORED;
    }
    return PROFILE_UNSCORED;
  }
  const branchId = work.branch || 'learning_other';
  const branch = branchById.get(branchId);
  return {
    key: branchId,
    label: branch?.label ?? humanize(branchId),
    color: BRANCH_COLORS[branchId] ?? '#5f6f46',
    order: branch?.order ?? 99,
  };
}

export function workColor(work, mode, variantSeed) {
  const { color } = colorBucket(work, mode);
  const unit = hashSeed(variantSeed ?? work?.id ?? '');
  const factor = 0.95 + unit * 0.1;
  return shadeHex(color, factor);
}

export function legendEntries(mode, branches = [], items = []) {
  const branchById = new Map(branches.map((branch, index) => [branch.id, { ...branch, order: index }]));
  const buckets = new Map();
  const seenWorkIds = new Set();

  for (const entry of items) {
    const work = entry?.work ?? entry;
    if (!work) continue;
    if (work.id && seenWorkIds.has(work.id)) continue;
    if (work.id) seenWorkIds.add(work.id);

    const bucket = colorBucket(work, mode, branchById);
    let current = buckets.get(bucket.key);
    if (!current) {
      current = { key: bucket.key, label: bucket.label, color: bucket.color, order: bucket.order ?? 99, works: 0, words: 0 };
      buckets.set(bucket.key, current);
    }
    current.works += 1;
    current.words += work.words ?? 0;
  }

  return [...buckets.values()].sort((a, b) => (a.order - b.order) || a.label.localeCompare(b.label));
}

function worstAspect(row, rowSum, side) {
  if (!row.length || rowSum <= 0 || side <= 0) return Infinity;
  let maxArea = -Infinity;
  let minArea = Infinity;
  for (let i = 0; i < row.length; i += 1) {
    const area = row[i].area;
    if (area > maxArea) maxArea = area;
    if (area < minArea) minArea = area;
  }
  if (minArea <= 0) return Infinity;
  const s2 = side * side;
  const sum2 = rowSum * rowSum;
  return Math.max((s2 * maxArea) / sum2, sum2 / (s2 * minArea));
}

function placeRow(row, rowSum, box, isFinalRow, out) {
  if (!row.length) return;
  const horizontal = box.rw >= box.rh;
  if (horizontal) {
    const thickness = isFinalRow ? box.rw : (box.rh > 0 ? Math.min(box.rw, rowSum / box.rh) : 0);
    let cy = box.ry;
    const endY = box.ry + box.rh;
    for (let i = 0; i < row.length; i += 1) {
      const last = i === row.length - 1;
      const ih = last ? Math.max(0, endY - cy) : (thickness > 0 ? row[i].area / thickness : 0);
      out.push({ item: row[i].item, x: box.rx, y: cy, w: Math.max(0, thickness), h: Math.max(0, ih) });
      cy += ih;
    }
    box.rx += thickness;
    box.rw = Math.max(0, box.rw - thickness);
  } else {
    const thickness = isFinalRow ? box.rh : (box.rw > 0 ? Math.min(box.rh, rowSum / box.rw) : 0);
    let cx = box.rx;
    const endX = box.rx + box.rw;
    for (let i = 0; i < row.length; i += 1) {
      const last = i === row.length - 1;
      const iw = last ? Math.max(0, endX - cx) : (thickness > 0 ? row[i].area / thickness : 0);
      out.push({ item: row[i].item, x: cx, y: box.ry, w: Math.max(0, iw), h: Math.max(0, thickness) });
      cx += iw;
    }
    box.ry += thickness;
    box.rh = Math.max(0, box.rh - thickness);
  }
}

/**
 * Bruls, Huizing, van Wijk (2000) squarified treemap tiling.
 * Items with positive `weight` completely tile `rect = { x, y, w, h }`.
 */
export function squarify(items, rect) {
  if (!Array.isArray(items) || !items.length || !rect || rect.w <= 0 || rect.h <= 0) {
    return [];
  }
  const positive = [];
  let totalWeight = 0;
  for (let i = 0; i < items.length; i += 1) {
    const weight = Number(items[i]?.weight);
    if (Number.isFinite(weight) && weight > 0) {
      positive.push({ item: items[i], weight });
      totalWeight += weight;
    }
  }
  if (!positive.length || totalWeight <= 0) {
    return [];
  }

  positive.sort((a, b) => b.weight - a.weight);
  const scale = (rect.w * rect.h) / totalWeight;
  const nodes = positive.map((entry) => ({ item: entry.item, area: entry.weight * scale }));

  const out = [];
  const box = { rx: rect.x, ry: rect.y, rw: rect.w, rh: rect.h };
  let row = [];
  let rowSum = 0;

  for (let i = 0; i < nodes.length; i += 1) {
    const next = nodes[i];
    const side = Math.min(box.rw, box.rh);
    if (!row.length) {
      row.push(next);
      rowSum = next.area;
      continue;
    }
    const currentWorst = worstAspect(row, rowSum, side);
    const nextRow = [...row, next];
    const nextSum = rowSum + next.area;
    if (worstAspect(nextRow, nextSum, side) <= currentWorst) {
      row = nextRow;
      rowSum = nextSum;
    } else {
      placeRow(row, rowSum, box, false, out);
      row = [next];
      rowSum = next.area;
    }
  }
  placeRow(row, rowSum, box, true, out);
  return out;
}

function insetRect(rect, pad) {
  if (pad <= 0 || rect.w <= pad * 4 || rect.h <= pad * 4) return rect;
  return {
    x: rect.x + pad,
    y: rect.y + pad,
    w: rect.w - pad * 2,
    h: rect.h - pad * 2,
  };
}

function splitPrimaryAndSecondary(rect, primaryWeight, secondaryWeight) {
  const total = primaryWeight + secondaryWeight;
  if (total <= 0) return [rect, { x: rect.x, y: rect.y, w: 0, h: 0 }];
  const horizontal = rect.rw !== undefined ? rect.rw >= rect.rh : rect.w >= rect.h;
  const ratio = primaryWeight / total;
  if (horizontal) {
    const seam = rect.w >= 14 ? 2 : 0;
    const avail = Math.max(0, rect.w - seam);
    const pw = avail * ratio;
    const sw = avail - pw;
    return [
      { x: rect.x, y: rect.y, w: pw, h: rect.h },
      { x: rect.x + pw + seam, y: rect.y, w: sw, h: rect.h },
    ];
  }
  const seam = rect.h >= 14 ? 2 : 0;
  const avail = Math.max(0, rect.h - seam);
  const ph = avail * ratio;
  const sh = avail - ph;
  return [
    { x: rect.x, y: rect.y, w: rect.w, h: ph },
    { x: rect.x, y: rect.y + ph + seam, w: rect.w, h: sh },
  ];
}

function placeTopicWorks(bucket, contentRect, workRects) {
  if (contentRect.w <= 0 || contentRect.h <= 0) return;
  const primary = bucket.primaryItems;
  const secondary = bucket.secondaryItems;

  if (primary.length && secondary.length) {
    const [primaryRect, secondaryRect] = splitPrimaryAndSecondary(
      contentRect,
      bucket.primaryWeight,
      bucket.secondaryWeight,
    );
    for (const tile of squarify(primary, primaryRect)) {
      workRects.push({
        work: tile.item.work,
        topicId: bucket.id,
        branchId: bucket.branchId,
        secondary: false,
        weight: tile.item.weight,
        x: tile.x,
        y: tile.y,
        w: tile.w,
        h: tile.h,
      });
    }
    for (const tile of squarify(secondary, secondaryRect)) {
      workRects.push({
        work: tile.item.work,
        topicId: bucket.id,
        branchId: bucket.branchId,
        secondary: true,
        weight: tile.item.weight,
        x: tile.x,
        y: tile.y,
        w: tile.w,
        h: tile.h,
      });
    }
    return;
  }

  const list = primary.length ? primary : secondary;
  for (const tile of squarify(list, contentRect)) {
    workRects.push({
      work: tile.item.work,
      topicId: bucket.id,
      branchId: bucket.branchId,
      secondary: tile.item.secondary,
      weight: tile.item.weight,
      x: tile.x,
      y: tile.y,
      w: tile.w,
      h: tile.h,
    });
  }
}

export function layoutLibrary({
  branches = [],
  topics = [],
  works = [],
  zoom = { level: 'all' },
  includeSecondary = false,
  rect,
}) {
  const branchInfo = new Map(branches.map((branch) => [branch.id, branch]));
  const topicInfo = new Map(topics.map((topic) => [topic.id, topic]));
  const topicBuckets = new Map();

  const ensureBucket = (topicId) => {
    let bucket = topicBuckets.get(topicId);
    if (!bucket) {
      const meta = topicInfo.get(topicId);
      if (!meta) return null;
      bucket = {
        id: topicId,
        branchId: meta.branch,
        label: humanize(topicId),
        primaryItems: [],
        secondaryItems: [],
        primaryWeight: 0,
        secondaryWeight: 0,
        weight: 0,
        works: 0,
        primaryWorks: 0,
        secondaryWorks: 0,
        words: 0,
      };
      topicBuckets.set(topicId, bucket);
    }
    return bucket;
  };

  let uniqueWorks = 0;
  let totalUniqueWords = 0;

  for (let i = 0; i < works.length; i += 1) {
    const work = works[i];
    if (!work || !work.branch || !work.topic || !topicInfo.has(work.topic)) continue;

    const primaryWeight = Math.max(work.words || 1, 1);
    const primaryBucket = ensureBucket(work.topic);
    let countsInView = false;

    const matchesZoom = (branchId, topicId) => {
      if (zoom?.level === 'concept') return topicId === zoom.topicId;
      if (zoom?.level === 'branch') return branchId === zoom.branchId;
      return true;
    };

    if (primaryBucket) {
      primaryBucket.primaryItems.push({ work, weight: primaryWeight, secondary: false });
      primaryBucket.primaryWeight += primaryWeight;
      primaryBucket.weight += primaryWeight;
      primaryBucket.works += 1;
      primaryBucket.primaryWorks += 1;
      primaryBucket.words += work.words ?? 0;
      if (matchesZoom(primaryBucket.branchId, primaryBucket.id)) countsInView = true;
    }

    if (includeSecondary && Array.isArray(work.secondary)) {
      const secWeight = Math.max(Math.round((work.words || 1) * 0.4), 1);
      for (let j = 0; j < work.secondary.length; j += 1) {
        const secId = work.secondary[j];
        if (!secId || secId === work.topic || !topicInfo.has(secId)) continue;
        const secBucket = ensureBucket(secId);
        if (!secBucket) continue;
        secBucket.secondaryItems.push({ work, weight: secWeight, secondary: true });
        secBucket.secondaryWeight += secWeight;
        secBucket.weight += secWeight;
        secBucket.works += 1;
        secBucket.secondaryWorks += 1;
        secBucket.words += work.words ?? 0;
        if (matchesZoom(secBucket.branchId, secBucket.id)) countsInView = true;
      }
    }

    if (countsInView) {
      uniqueWorks += 1;
      totalUniqueWords += work.words ?? 0;
    }
  }

  const branchRects = [];
  const topicRects = [];
  const workRects = [];

  if (!rect || rect.w <= 0 || rect.h <= 0) {
    return {
      branchRects,
      topicRects,
      workRects,
      stats: { uniqueWorks: 0, placements: 0, secondaryPlacements: 0, words: 0 },
    };
  }

  const branchMap = new Map();
  for (const bucket of topicBuckets.values()) {
    if (bucket.weight <= 0) continue;
    let branchBucket = branchMap.get(bucket.branchId);
    if (!branchBucket) {
      const info = branchInfo.get(bucket.branchId);
      branchBucket = {
        id: bucket.branchId,
        label: info?.label ?? humanize(bucket.branchId),
        topics: [],
        weight: 0,
        works: 0,
        words: 0,
      };
      branchMap.set(bucket.branchId, branchBucket);
    }
    branchBucket.topics.push(bucket);
    branchBucket.weight += bucket.weight;
    branchBucket.works += bucket.works;
    branchBucket.words += bucket.words;
  }

  if (zoom?.level === 'concept') {
    const bucket = topicBuckets.get(zoom.topicId);
    const outer = insetRect(rect, 2);
    if (bucket && bucket.weight > 0) {
      const branchId = bucket.branchId;
      const bInfo = branchInfo.get(branchId);
      branchRects.push({
        id: branchId,
        label: bInfo?.label ?? humanize(branchId),
        x: rect.x,
        y: rect.y,
        w: rect.w,
        h: rect.h,
        headerH: 0,
        works: bucket.works,
        words: bucket.words,
      });
      topicRects.push({
        id: bucket.id,
        branchId,
        label: bucket.label,
        x: outer.x,
        y: outer.y,
        w: outer.w,
        h: outer.h,
        headerH: 0,
        works: bucket.works,
        primaryWorks: bucket.primaryWorks,
        secondaryWorks: bucket.secondaryWorks,
        words: bucket.words,
      });
      placeTopicWorks(bucket, outer, workRects);
    }
  } else if (zoom?.level === 'branch') {
    const branchBucket = branchMap.get(zoom.branchId);
    if (branchBucket && branchBucket.weight > 0) {
      branchRects.push({
        id: branchBucket.id,
        label: branchBucket.label,
        x: rect.x,
        y: rect.y,
        w: rect.w,
        h: rect.h,
        headerH: 0,
        works: branchBucket.works,
        words: branchBucket.words,
      });
      const topicTiles = squarify(branchBucket.topics, rect);
      for (const tile of topicTiles) {
        const box = insetRect(tile, 1.5);
        const headerH = box.h >= 42 && box.w >= 56 ? 22 : 0;
        topicRects.push({
          id: tile.item.id,
          branchId: branchBucket.id,
          label: tile.item.label,
          x: box.x,
          y: box.y,
          w: box.w,
          h: box.h,
          headerH,
          works: tile.item.works,
          primaryWorks: tile.item.primaryWorks,
          secondaryWorks: tile.item.secondaryWorks,
          words: tile.item.words,
        });
        const contentRect = {
          x: box.x + 1,
          y: box.y + headerH,
          w: Math.max(0, box.w - 2),
          h: Math.max(0, box.h - headerH - 1),
        };
        placeTopicWorks(tile.item, contentRect, workRects);
      }
    }
  } else {
    const branchList = [...branchMap.values()].filter((b) => b.weight > 0);
    for (const bTile of squarify(branchList, rect)) {
      const bBox = insetRect(bTile, 1.5);
      const bHeaderH = bBox.h >= 54 && bBox.w >= 72 ? 24 : 0;
      const bItem = bTile.item;
      branchRects.push({
        id: bItem.id,
        label: bItem.label,
        x: bBox.x,
        y: bBox.y,
        w: bBox.w,
        h: bBox.h,
        headerH: bHeaderH,
        works: bItem.works,
        words: bItem.words,
      });
      const bContent = {
        x: bBox.x + 1,
        y: bBox.y + bHeaderH,
        w: Math.max(0, bBox.w - 2),
        h: Math.max(0, bBox.h - bHeaderH - 1),
      };
      for (const tTile of squarify(bItem.topics, bContent)) {
        const tBox = insetRect(tTile, 1);
        const tHeaderH = tBox.h >= 42 && tBox.w >= 54 ? 17 : 0;
        const tItem = tTile.item;
        topicRects.push({
          id: tItem.id,
          branchId: bItem.id,
          label: tItem.label,
          x: tBox.x,
          y: tBox.y,
          w: tBox.w,
          h: tBox.h,
          headerH: tHeaderH,
          works: tItem.works,
          primaryWorks: tItem.primaryWorks,
          secondaryWorks: tItem.secondaryWorks,
          words: tItem.words,
        });
        const tContent = {
          x: tBox.x + 1,
          y: tBox.y + tHeaderH,
          w: Math.max(0, tBox.w - 2),
          h: Math.max(0, tBox.h - tHeaderH - 1),
        };
        placeTopicWorks(tItem, tContent, workRects);
      }
    }
  }

  let secondaryPlacements = 0;
  for (let i = 0; i < workRects.length; i += 1) {
    if (workRects[i].secondary) secondaryPlacements += 1;
  }

  return {
    branchRects,
    topicRects,
    workRects,
    stats: {
      uniqueWorks,
      placements: workRects.length,
      secondaryPlacements,
      words: totalUniqueWords,
    },
  };
}
