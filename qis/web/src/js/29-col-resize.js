// ── 표 열 너비 조절 — 목록 표(.tw) 머리글의 오른쪽 경계를 끌면 그 열 너비가 바뀜, 두 번 누르면 원래대로 ──
// 화면 · 머리글 이름별로 이 브라우저에 기억 · 두 번 누르면 그 표 전체가 원래 너비로 (shortcut: 열 이름이 바뀌면 기억한 너비는 버려짐 — 문제되면 표마다 id 를 둘 것)
const COLW_KEY = 'qis_colw';
const colwAll = () => {
  try {
    return JSON.parse(localStorage.getItem(COLW_KEY) || '{}');
  } catch (e) {
    return {};
  }
};
const colwKey = (t) => state.tab + ':' + [...t.tHead.rows[0].cells].map((c) => c.textContent.replace(/[↕▲▼]/g, '').trim()).join('|');
function colwCols(t) {
  let g = t.querySelector(':scope > colgroup');
  if (!g) {
    g = document.createElement('colgroup');
    t.insertBefore(g, t.firstChild);
  }
  const n = t.tHead.rows[0].cells.length;
  while (g.children.length < n) g.appendChild(document.createElement('col'));
  return [...g.children];
}
function colwApply() {
  if (document.body.classList.contains('mob')) return;
  const W = colwAll();
  document.querySelectorAll('.tw table').forEach((t) => {
    const w = t.tHead && t.tHead.rows.length && W[colwKey(t)];
    if (w) colwSet(t, w);
  });
}
// 열 너비를 모두 px 로 고정 — 자동 너비 표는 한 열만 넓혀도 다른 열과 나눠 가져 거의 안 넓어지므로
function colwSet(t, w) {
  const cs = colwCols(t);
  let sum = 0;
  cs.forEach((c, i) => {
    const px = w[i] || Math.round(t.tHead.rows[0].cells[i].getBoundingClientRect().width);
    if (c.style.width !== px + 'px') c.style.width = px + 'px';
    sum += px;
  });
  t.style.tableLayout = 'fixed';
  t.style.width = t.style.minWidth = sum + 'px';
}
const colwNow = (t) => Object.fromEntries([...t.tHead.rows[0].cells].map((c, i) => [i, Math.round(c.getBoundingClientRect().width)]));
function colwSave(t, w) {
  const W = colwAll();
  if (w) W[colwKey(t)] = w;
  else delete W[colwKey(t)];
  try {
    localStorage.setItem(COLW_KEY, JSON.stringify(W));
  } catch (e) {}
}
const colwEdge = (e) => {
  const th = e.target.closest && e.target.closest('.tw thead th');
  if (!th || document.body.classList.contains('mob') || th.cellIndex === th.parentNode.cells.length - 1) return null;
  return th.getBoundingClientRect().right - e.clientX < 7 ? th : null;
};
let colwDrag = null;
document.addEventListener(
  'mousedown',
  (e) => {
    const th = colwEdge(e);
    if (!th) return;
    e.preventDefault();
    e.stopPropagation();
    const t = th.closest('table'),
      w = colwNow(t);
    colwSet(t, w);
    colwDrag = { t, i: th.cellIndex, w, x: e.clientX, w0: w[th.cellIndex], moved: false };
  },
  true,
);
document.addEventListener('mousemove', (e) => {
  if (!colwDrag) return;
  const d = colwDrag;
  d.moved = true;
  d.w[d.i] = Math.max(40, Math.round(d.w0 + e.clientX - d.x));
  colwSet(d.t, d.w);
});
document.addEventListener('mouseup', () => {
  if (!colwDrag) return;
  const d = colwDrag;
  colwDrag = null;
  if (d.moved) colwSave(d.t, d.w);
  colwUp = Date.now();
});
// 끌기를 끝낸 자리의 click 이 정렬로 이어지지 않게
let colwUp = 0;
document.addEventListener('click', (e) => Date.now() - colwUp < 250 && e.target.closest && e.target.closest('.tw thead') && e.stopPropagation(), true);
document.addEventListener(
  'dblclick',
  (e) => {
    const th = colwEdge(e);
    if (!th) return;
    e.stopPropagation();
    colwSave(th.closest('table'), null);
    render();
  },
  true,
);
// 화면을 다시 그릴 때마다(목록만 바꿔 그리는 경우 포함) 기억한 너비를 다시 입힘
new MutationObserver(() => {
  if (!colwDrag) colwApply();
}).observe(document.body, { childList: true, subtree: true });
