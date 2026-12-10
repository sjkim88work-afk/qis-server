// ── 표 열 너비 조절 — 목록 표(.tw) 머리글의 오른쪽 경계를 끌면 그 열 너비가 바뀜, 두 번 누르면 원래대로 ──
// 화면 · 머리글 이름별로 이 브라우저에 기억 (shortcut: 열 이름이 바뀌면 기억한 너비는 버려짐 — 문제되면 표마다 id 를 둘 것)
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
  const W = colwAll();
  document.querySelectorAll('.tw table').forEach((t) => {
    const w = t.tHead && t.tHead.rows.length && W[colwKey(t)];
    if (!w) return;
    const cs = colwCols(t);
    Object.entries(w).forEach(([i, px]) => cs[i] && (cs[i].style.width = px + 'px'));
  });
}
function colwSave(t, i, px) {
  const W = colwAll(),
    k = colwKey(t);
  if (px == null) {
    if (W[k]) delete W[k][i];
    if (W[k] && !Object.keys(W[k]).length) delete W[k];
  } else (W[k] = W[k] || {})[i] = px;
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
      col = colwCols(t)[th.cellIndex];
    colwDrag = { t, i: th.cellIndex, col, x: e.clientX, w: th.getBoundingClientRect().width, moved: false };
  },
  true,
);
document.addEventListener('mousemove', (e) => {
  if (!colwDrag) return;
  colwDrag.moved = true;
  colwDrag.col.style.width = Math.max(40, Math.round(colwDrag.w + e.clientX - colwDrag.x)) + 'px';
});
document.addEventListener('mouseup', () => {
  if (!colwDrag) return;
  const d = colwDrag;
  colwDrag = null;
  if (d.moved) colwSave(d.t, d.i, parseInt(d.col.style.width));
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
    colwSave(th.closest('table'), th.cellIndex, null);
    render();
  },
  true,
);
// 화면을 다시 그릴 때마다(목록만 바꿔 그리는 경우 포함) 기억한 너비를 다시 입힘
new MutationObserver(() => {
  if (!colwDrag) colwApply();
}).observe(document.body, { childList: true, subtree: true });
