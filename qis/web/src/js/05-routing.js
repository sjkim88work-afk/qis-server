/* ================= 화면 라우팅 ================= */
const NAV_GRP = { issue: '이슈 관리', dash: '부적합 관리', insp: '정기검사 관리', sup: '분석', master: '관리' }; // 좌측 사이드바 묶음 머리글 (묶음의 첫 화면에만)
/* 좌측 사이드바 모드(창 너비 1400px 이상)면 머리글의 관리 · 저작권을 사이드바 맨 아래로 옮기고, 아니면 머리글의 원래 자리로 되돌림 */
const NAV_MQ = window.matchMedia ? window.matchMedia('(min-width:1400px)') : null; // css/25-renewal.css 의 사이드바 조건과 같은 값
const NAV_FT_IDS = ['hdrAdm', 'copyInfo'];
const navSide = () => !!(NAV_MQ && NAV_MQ.matches);
function navFoot() {
  const nav = $('#nav'),
    hd = document.querySelector('header');
  if (!nav || !hd) return;
  let ft = $('#navFt') || window.__navFt || null; // 떼어 둔 구역(문서 밖)도 재사용 — 그 안에 옮겨 둔 항목이 들어 있음
  const find = (i) => $('#' + i) || (ft && ft.querySelector('#' + i)) || null;
  if (navSide()) {
    if (!ft) {
      ft = document.createElement('div');
      ft.id = 'navFt';
      ft.className = 'navft noprint';
    }
    window.__navFt = ft;
    nav.appendChild(ft);
    NAV_FT_IDS.forEach((i) => {
      const e = find(i);
      if (e) ft.appendChild(e);
    });
  } else {
    // 머리글의 원래 순서: … 저작권 · 관리 (hdrBk 는 자리 표시)
    const bk = $('#hdrBk');
    NAV_FT_IDS.forEach((i) => {
      const e = find(i);
      if (e && e.parentNode !== hd) hd.insertBefore(e, bk);
    });
    if (ft) ft.remove();
    window.__navFt = null;
  }
}
// 창 너비가 기준을 넘나들면 아래 칸만 옮김 (화면 전체를 다시 그리지 않음 — 쓰던 입력을 지우지 않게)
try {
  if (NAV_MQ) NAV_MQ.addEventListener('change', navFoot);
} catch (e) {}
const TABS = [
  ['home', '메인'],
  ['issue', '이슈'],
  ['qrqc', '신속대응'],
  ['dash', '대시보드'],
  ['prog', '진행 현황'],
  ['defect', '불량 관리'],
  ['ncr', 'NCR / 8D'],
  ['case', 'RCA'],
  ['insp', '정기검사'],
  ['sup', '협력사 품질'],
  ['copq', 'COPQ'],
  ['kpi', 'KPI'],
  ['master', '기준정보'],
  ['data', '설정 · 백업'],
];
const state = {
  setTab: 'general',
  tab: 'home',
  ipf: { status: '', q: '' }, // 정기검사 목록 필터
  dashMonth: today().slice(0, 7),
  df: { from: today().slice(0, 4) + '-01-01', to: '', sup: '', status: '', type: '', q: '' },
  nf: { status: 'open', q: '', sup: '', type: '', from: '', to: '' },
  defView: 'all', // 불량 관리의 보기: all = 불량 목록 · inv = 귀책 조사 중 (FAR). 예전의 FAR 메뉴가 여기로 옴
  ivf: { status: 'open', q: '' },
  supFrom: today().slice(0, 4) + '-01-01',
  supTo: today(),
  copqYear: today().slice(0, 4),
};
// 보이는 화면: 공유본은 협력사 품질 · 기준정보 · 설정을 숨김
const RO_TABS = SHARE ? ['home', 'issue', 'qrqc', 'dash', 'prog', 'defect', 'ncr', 'case', 'insp', 'copq', 'kpi'] : TABS.map((t) => t[0]);
function go(t) {
  // FAR 는 불량 관리 안의 보기 ‘귀책 조사 중’ — go('inv') 는 그 보기를 엶 (예전 메뉴 이름을 쓰는 곳과 맞춤)
  if (t === 'inv') {
    state.defView = 'inv';
    t = 'defect';
  } else if (t === 'defect') state.defView = 'all';
  if (!RO_TABS.includes(t)) t = 'home';
  state.tab = t;
  render();
  window.scrollTo(0, 0);
}
