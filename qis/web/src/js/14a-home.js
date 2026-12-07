/* ================= 메인화면 — 대분류 카드 (이슈 관리 · 부적합 관리 · 정기검사 관리) ================= */
function renderHome() {
  const T = inspTargets(),
    st = T.map(inspState),
    nI = (...ks) => st.filter((s) => ks.includes(s)).length;
  const issOpen = (db.issues || []).filter((i) => !i.closedAt),
    waitN = issOpen.filter(issWait).length,
    qqOpen = qqAll().filter((r) => !qqDone(r)),
    ncrOpen = db.ncrs.filter((n) => ncrStatus(n) !== '종결').length,
    cases = progCases(),
    lateN = cases.filter((c) => c.late.length).length, // 진행 현황 '지연'과 같은 기준 (정기검사 포함)
    defOpen = db.defects.filter((d) => !isDone(d)).length,
    invs = db.defects.filter(invOpen).length,
    rcaOpen = (db.cases || []).filter((c) => c.Status === '진행중' || c.Status === '보류').length;
  const kp = (label, v, sub, cls, js) =>
    `<div class="kpi go ${v ? cls : 'z'}" onclick="${js}"><div class="l">${label}<span class="s">${sub}</span></div><div class="v">${v}</div></div>`;
  const b = (l, js, p) => `<button class="b s${p ? ' p' : ''}" onclick="${js}">${l}</button>`;
  const card = (title, note, tiles, btns) =>
    `<div class="kg"><h4>${title} <span>${note}</span></h4>${tiles.join('')}<div class="row noprint" style="margin:8px 10px 2px;gap:6px;flex-wrap:wrap">${btns.join('')}</div></div>`;
  const link = (k, l) => (RO_TABS.includes(k) ? `<button class="b" onclick="go('${k}')">${l}</button>` : '');
  return `<div class="pl pld">
  <div class="row pldtop" style="margin-bottom:12px;align-items:baseline"><h2 style="margin:0;font-size:22px">QIS</h2><span class="muted" style="font-size:13px">${esc(db.settings.company || '품질정보시스템')} · ${esc(today())}</span><span class="sp" style="flex:1"></span>${
    lateN ? `<button type="button" class="bg bad" onclick="dashGo('late')" title="누르면 지연 건만 보기">지연 ${lateN}건</button>` : '<span class="bg ok">지연 없음</span>'
  }</div>
  <div class="kgs">
  ${card(
    '이슈 관리',
    '접수 · 분류 · 신속대응',
    [
      kp('진행 중 이슈', issOpen.length, `분류 대기 ${waitN}`, 'on', "go('issue')"),
      kp('신속대응 진행 중', qqOpen.length, `계획일 초과 R ${qqRedN()}`, qqRedN() ? 'bad' : 'on', "go('qrqc')"),
    ],
    [b('이슈', "go('issue')"), b('신속대응', "go('qrqc')"), ...(RO ? [] : [b('+ 이슈 등록', 'editIssue()', true), b('+ 신속대응 등록', 'editQrqc()')])],
  )}
  ${card(
    '부적합 관리',
    '불량 · NCR / 8D · RCA',
    [
      kp('미완료 불량', defOpen, `귀책 조사 중 ${invs}`, 'on', "go('defect')"),
      kp('미종결 NCR', ncrOpen, `유효성 검증 · 회신 추적`, 'on', "go('ncr')"),
      kp('진행 중 RCA', rcaOpen, `내가 챙길 ${czBadgeN()}`, 'on', "go('case')"),
      kp('기한 지연', lateN, '진행 현황 기준', 'bad', "dashGo('late')"),
    ],
    [b('대시보드', "go('dash')"), b('진행 현황', "go('prog')"), b('불량 관리', "go('defect')"), b('NCR / 8D', "go('ncr')"), b('RCA', "go('case')"), ...(RO ? [] : [b('+ 불량 등록', 'editDefect()', true)])],
  )}
  ${card(
    '정기검사 관리',
    '협력사 부품 정기검사',
    [
      kp('대상 부품', T.length, '주기를 정한 부품', 'on', "go('insp')"),
      kp('도래 · 미검사', nI('soon', 'none'), `예정일 ${INSP_SOON}일 안`, 'warn', "state.ipf={status:'due',q:''};go('insp')"),
      kp('지연 · 재검사', nI('late', 'ng'), '예정일이 지남 · 불합격', 'bad', "state.ipf={status:'late',q:''};go('insp')"),
    ],
    [b('정기검사', "go('insp')"), ...(RO ? [] : [b('+ 검사 등록', 'editInsp()', true), b('차종 주기 설정', 'inspModelCycles()')])],
  )}
  </div>
  <div class="row noprint" style="gap:6px;flex-wrap:wrap;margin-top:4px"><span class="muted" style="font-size:12px;margin-right:4px">분석 · 관리</span>${link('sup', '협력사 품질')}${link('copq', 'COPQ')}${link('master', '기준정보')}${link('data', '설정 · 백업')}</div>
  </div>`;
}
