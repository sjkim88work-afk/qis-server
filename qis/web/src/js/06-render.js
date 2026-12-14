/* ================= 화면 그리기 · 머리글 · 로고 · 서명 ================= */
let dashItems = []; // 대시보드 ‘오늘 챙길 일’ 항목 (14-dashboard.js 가 채움)
function render() {
  // 예전 메뉴 이름 'inv' (FAR) 로 온 경우: 불량 관리의 보기 ‘귀책 조사 중’ 으로 맞춤
  if (state.tab === 'inv') {
    state.tab = 'defect';
    state.defView = 'inv';
  }
  const own = !sevMemo;
  if (own) {
    sevMemo = new Map();
    pcMemo = {};
  }
  try {
    renderInner();
    if (typeof czModalSync === 'function') czModalSync();
  } finally {
    if (own) {
      sevMemo = null;
      pcMemo = null;
    }
  }
}
function renderInner() {
  if (!RO_TABS.includes(state.tab)) state.tab = 'home'; // 없는 화면
  try {
    czSyncAll();
  } catch (e) {}
  const navFt0 = $('#navFt'),
    navTop = $('#nav').scrollTop;
  if (navFt0) {
    navFt0.remove();
    window.__navFt = navFt0;
  } // 사이드바 하단(사용자 · 관리 · 저작권)은 innerHTML 교체 전에 떼어 두고 기억함
  let navG = '';
  $('#nav').innerHTML = TABS.filter(([k]) => RO_TABS.includes(k))
    .map(([k, l]) => {
      const n =
        k === 'case'
          ? czBadgeN()
          : k === 'prog'
            ? progBadgeN()
            : k === 'defect'
              ? invLateN()
              : k === 'issue'
                ? issWaitN()
                : k === 'qrqc'
                  ? qqRedN()
                  : k === 'insp'
                    ? inspLateN()
                    : 0;
      const g = NAV_GRP[k] || navG,
        gh = g !== navG ? `<div class="gh">${g}</div>` : '';
      navG = g;
      return (
        gh +
        `<button class="${state.tab === k ? 'on' : ''}" onclick="go('${k}')">${l}${
          n ? ` <span class="bg bad" style="font-size:10.5px">${n}</span>` : ''
        }</button>`
      );
    })
    .join('');
  navFoot();
  $('#nav').scrollTop = navTop; // 낮은 창에서 메뉴를 내려 둔 위치 유지
  $('#dlParts').innerHTML = db.parts.map((p) => `<option value="${esc(p.partNo)}">${esc(p.name)} · ${esc(supName(p.supplierId))}</option>`).join('');
  $('#dlOwners').innerHTML = db.settings.owners.map((o) => `<option value="${esc(o)}">`).join('');
  $('#dlSources').innerHTML = db.settings.sources.map((o) => `<option value="${esc(o)}">`).join('');
  const f =
    {
      home: renderHome,
      insp: renderInsp,
      issue: renderIssue,
      qrqc: renderQrqc,
      case: czRender,
      dash: renderDash,
      prog: renderProg,
      defect: renderDefect,
      ncr: renderNcr,
      sup: renderSup,
      copq: renderCopq,
      kpi: renderKpi,
      master: renderMaster,
      data: renderData,
    }[state.tab] || ((state.tab = 'home'), renderHome);
  $('#view').innerHTML = f();
  renderBrand();
  updateSaveInfo();
}
// 표 칸 정리: 공백 없는 짧은 값(14자 이하)만 든 칸은 줄바꿈하지 않음 — 날짜·번호·품번·분류·담당자
function fitCells(root) {
  (root || document).querySelectorAll('td').forEach((td) => {
    if (td.dataset.fit || td.querySelector('input,select,textarea')) return;
    td.dataset.fit = '1';
    // 여러 줄 칸의 첫 줄이 품번·번호 같은 공백 없는 값이면 그 줄만 한 줄로
    const f = td.firstChild;
    if (f && f.nodeType === 3) {
      const t = f.textContent.trim();
      if (t && t.length <= 24 && !/\s/.test(t)) {
        const sp = document.createElement('span');
        sp.className = 'nwi';
        sp.textContent = f.textContent;
        td.replaceChild(sp, f);
      }
    }
    const lines = td.innerHTML
      .split(/<br\s*\/?>|<div[\s>]/i)
      .map((x) =>
        x
          .replace(/<[^>]*>/g, '')
          .replace(/&[a-z]+;/g, 'x')
          .trim(),
      )
      .filter(Boolean);
    if (lines.length && lines.every((l) => l.length <= 14 && !/\s.*\s.*\s/.test(l))) td.classList.add('nw');
  });
}
(() => {
  let q = null;
  const run = () => {
    q = null;
    try {
      fitCells($('#view'));
    } catch (e) {}
    try {
      roSweep($('#view'));
    } catch (e) {}
    try {
      fitCharts(document);
    } catch (e) {}
  };
  const start = () => {
    const v = $('#view');
    if (!v) return setTimeout(start, 50);
    new MutationObserver(() => {
      if (!q) q = requestAnimationFrame(run);
    }).observe(v, { childList: true, subtree: true });
    run();
  };
  start();
})();
// 머리글 · 공유본 메타 · SQLite 내보내기에 적는 버전: 프로그램이 알려 준 버전, 공유본이면 만들 때 적힌 버전
const APP_VER = SRV ? String(SRV.server) : (SHARE && SHARE.meta && SHARE.meta.ver) || '';
function renderBrand() {
  const S = db.settings,
    tab = (TABS.find((t) => t[0] === state.tab) || [])[1] || '';
  $('#brand').innerHTML = S.logo ? `<img class="brandlogo" src="${esc(S.logo)}" alt="로고">` : '';
  $('#appTitle').innerHTML = `${esc(
    S.company ? S.company + ' 품질관리' : 'QIS',
  )} <span style="font:600 11px/1 var(--f-mono,monospace);color:var(--sub);vertical-align:middle">ver ${APP_VER}</span>`;
  document.title = (RO ? '[읽기 전용] ' : '') + (S.company ? S.company + ' 품질관리' : 'QIS'); // 설치 앱 창 제목: ‘QIS - 회사 품질관리’
  $('#printHead').innerHTML = `${S.logo ? `<img src="${esc(S.logo)}" alt="">` : ''}<div class="t"><b>${esc(S.company || '품질관리')} — ${esc(tab)}${
    state.tab === 'dash' ? ' (' + esc(state.dashMonth) + ')' : ''
  }</b><span>${esc(S.dept)}</span></div><div class="d">출력일 ${today()}</div>`;
}
function logoHead() {
  const S = db.settings;
  return S.logo || S.company
    ? `<div style="display:flex;align-items:center;gap:12px;border-bottom:2px solid #0B4F4D;padding-bottom:8px;margin-bottom:12px">${
        S.logo ? `<img src="${esc(S.logo)}" style="max-height:44px;max-width:180px;object-fit:contain">` : ''
      }<div style="flex:1"><b style="font-size:15px">${esc(S.company)}</b><br><span style="font-size:11px;color:#555">${esc(S.dept)}</span></div>
        <div style="font-size:11px;color:#555">출력일 ${today()}</div></div>`
    : '';
}
async function setLogo(f) {
  if (!f) return;
  try {
    let url;
    if (f.type === 'image/svg+xml' || /\.svg$/i.test(f.name)) {
      if (f.size > 300000) throw new Error('SVG 파일이 너무 큽니다 (300KB 이하)');
      const t = await f.text();
      url = 'data:image/svg+xml;base64,' + btoa(unescape(encodeURIComponent(t)));
    } else {
      if (!f.type.startsWith('image/')) throw new Error('이미지 파일(PNG, JPG, SVG)을 선택하세요');
      const im = await readImg(f),
        sc = Math.min(1, 600 / im.naturalWidth, 200 / im.naturalHeight);
      const c = document.createElement('canvas');
      c.width = Math.max(1, Math.round(im.naturalWidth * sc));
      c.height = Math.max(1, Math.round(im.naturalHeight * sc));
      c.getContext('2d').drawImage(im, 0, 0, c.width, c.height);
      url = c.toDataURL('image/png');
    }
    db.settings.logo = url;
    save();
    render();
    toast('로고가 적용되었습니다');
  } catch (e) {
    toast('로고 적용 실패: ' + e.message);
  }
}
async function setSign(nm, f) {
  if (!f) return;
  try {
    const im = await readImg(f);
    const sc = Math.min(1, 360 / im.naturalWidth, 120 / im.naturalHeight),
      c = document.createElement('canvas');
    c.width = Math.max(1, Math.round(im.naturalWidth * sc));
    c.height = Math.max(1, Math.round(im.naturalHeight * sc));
    const x = c.getContext('2d');
    x.drawImage(im, 0, 0, c.width, c.height);
    const d = x.getImageData(0, 0, c.width, c.height),
      a = d.data;
    for (let k = 0; k < a.length; k += 4) {
      const l = (a[k] + a[k + 1] + a[k + 2]) / 3;
      if (l > 200) a[k + 3] = 0;
      else if (l > 150) a[k + 3] = Math.round((200 - l) * 5);
    }
    x.putImageData(d, 0, 0);
    db.settings.signs = { ...(db.settings.signs || {}), [nm]: c.toDataURL('image/png') };
    save();
    render();
    toast(`${nm} 서명이 등록되었습니다 (흰 배경 자동 제거)`);
  } catch (e) {
    toast('서명 등록 실패: ' + e.message);
  }
}
async function clearSign(nm) {
  if (!(await askConfirm({ title: `${nm} 서명을 삭제할까요?` }))) return;
  const g = { ...(db.settings.signs || {}) };
  delete g[nm];
  db.settings.signs = g;
  save();
  render();
}
async function clearLogo() {
  if (!(await askConfirm({ title: '로고를 삭제할까요?', msg: '상단 바와 출력물에서 로고가 빠집니다.' }))) return;
  const snap = await takeSnap();
  db.settings.logo = '';
  save();
  render();
  offerUndo(snap, '로고를 삭제했습니다');
}
