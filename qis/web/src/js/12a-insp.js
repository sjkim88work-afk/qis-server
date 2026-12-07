/* ================= 정기검사 (협력사 부품 정기검사 — 차종별로 묶어 봄) =================
   · 주기: 차종별 기본 주기(settings.inspCycles[차종], 개월) + 부품 예외(parts[i].inspCycle). 주기가 정해지는 부품만 대상
   · 부품이 속한 차종 = 부품 기준정보의 차종 + BOM 에서 그 부품을 쓰는 제품의 차종. 캐리오버(C/O) 부품은 여러 차종에 공용 —
     검사는 부품 하나에 한 번이고 쓰는 모든 차종에 같이 반영. 주기는 쓰는 차종 중 가장 짧은 것
   · 검사 기록은 db.inspections: {id, partNo, date, result('합격'|'불합격'), inspector, note, reportDocs:[첨부 id], defectId?}
   · 다음 예정일 = 최근 검사일 + 주기 (검사 기록이 없으면 오늘 → 바로 도래). 저장하지 않고 화면에서 계산 */
const INSP_SOON = 30; // 예정일이 이 안이면 '도래'
const INSP_CO = 'C/O'; // 부품 기준정보에서 캐리오버를 뜻하는 차종 값
const inspAll = () => db.inspections || (db.inspections = []);
const inspById = (id) => inspAll().find((r) => r.id === id);
const inspOf = (partNo) =>
  inspAll()
    .filter((r) => r.partNo === partNo)
    .sort((a, b) => (b.date || '').localeCompare(a.date || '') || String(b.createdAt || '').localeCompare(String(a.createdAt || '')));
const inspCycles = () => (db.settings.inspCycles && typeof db.settings.inspCycles === 'object' ? db.settings.inspCycles : (db.settings.inspCycles = {}));
// 부품이 속한 차종들 (기준정보의 차종 + BOM 에서 쓰는 제품의 차종). C/O 는 차종이 아니므로 뺌
function inspModelsOf(p) {
  const s = new Set();
  if (p.model && p.model !== INSP_CO) s.add(p.model);
  try {
    bomPartUse(p).fgs.forEach((fg) => {
      const m = bomFg(fg).model;
      if (m && m !== INSP_CO) s.add(m);
    });
  } catch (e) {}
  return [...s].sort(kcmp);
}
const inspIsCO = (p) => p.model === INSP_CO || inspModelsOf(p).length > 1;
// 적용 주기(개월): 부품 예외가 있으면 그것, 아니면 속한 차종들의 기본 주기 중 가장 짧은 것. 0 = 대상 아님
function inspCycleOf(p) {
  if (num(p.inspCycle) > 0) return num(p.inspCycle);
  const c = inspCycles(),
    ms = inspModelsOf(p)
      .map((m) => num(c[m]))
      .filter((n) => n > 0);
  return ms.length ? Math.min(...ms) : 0;
}
const inspModelLabel = (p) => {
  const ms = inspModelsOf(p);
  return (inspIsCO(p) ? '공용 ' : '') + (ms.join(' · ') || (p.model === INSP_CO ? '(쓰는 차종 없음)' : '차종 미정'));
};
const inspTargets = () => db.parts.filter((p) => inspCycleOf(p) > 0).sort((a, b) => (a.partNo || '').localeCompare(b.partNo || ''));
const inspLast = (p) => inspOf(p.partNo)[0] || null;
const inspDue = (p) => {
  const l = inspLast(p);
  return l && l.date ? addMonths(l.date, inspCycleOf(p)) : today();
};
// 상태: late(예정일 지남) · ng(최근 결과 불합격 — 재검사) · none(검사 기록 없음) · soon(예정일 30일 안) · ok
function inspState(p) {
  const l = inspLast(p),
    due = inspDue(p),
    t = today();
  if (!l) return 'none';
  if (l.result === '불합격') return 'ng';
  if (due < t) return 'late';
  if (diffDays(t, due) <= INSP_SOON) return 'soon';
  return 'ok';
}
// 불합격 기록 → 연결된 불량의 NCR
const inspNcrOf = (r) => {
  const d = r && r.defectId && db.defects.find((x) => x.id === r.defectId);
  return d ? (d.ncrId && db.ncrs.find((n) => n.id === d.ncrId)) || db.ncrs.find((n) => (n.defectIds || []).includes(d.id)) || null : null;
};
// 다음 할 일: 불합격이면 재검사 — NCR 이 있으면 협력사 대책을 기다려 그 검증 기한(없으면 회신 기한)에, 없으면 불합격 날부터 바로. 아니면 주기에 따른 다음 검사
const inspNext = (p) => {
  const l = inspLast(p);
  if (!l || l.result !== '불합격') return { next: '정기검사', nextDate: inspDue(p) };
  const n = inspNcrOf(l);
  return { next: '재검사', nextDate: (n && ncrStatus(n) !== '종결' && (n.verifyDue || n.dueDate)) || l.date };
};
const INSP_ST = { late: ['bad', '지연'], ng: ['bad', '불합격 · 재검사'], none: ['warn', '미검사'], soon: ['warn', '도래'], ok: ['ok', '정상'] };
const INSP_ORD = { late: 0, ng: 1, none: 2, soon: 3, ok: 4 };
const inspBadge = (s) => `<span class="bg ${INSP_ST[s][0]}">${INSP_ST[s][1]}</span>`;
const inspLateN = () => inspTargets().filter((p) => ['late', 'ng'].includes(inspState(p))).length;
const inspSoonN = () => inspTargets().filter((p) => ['soon', 'none'].includes(inspState(p))).length;
const inspPartLabel = (p) => `${p.partNo} ${p.name || ''}`.trim();

/* ---------------- 목록 ---------------- */
function renderInsp() {
  const f = (state.ipf = state.ipf || { status: '', q: '', model: '' }),
    T = inspTargets(),
    m = today().slice(0, 7),
    rows = T.map((p) => ({ p, st: inspState(p), l: inspLast(p), due: inspDue(p), ms: inspModelsOf(p), co: inspIsCO(p) }));
  const n = (...ks) => rows.filter((r) => ks.includes(r.st)).length;
  let L = rows;
  if (f.status === 'due') L = L.filter((r) => ['late', 'ng', 'none', 'soon'].includes(r.st));
  else if (f.status) L = L.filter((r) => r.st === f.status);
  if (f.q) {
    const q = f.q.toLowerCase();
    L = L.filter((r) => [r.p.partNo, r.p.name, r.p.model, r.ms.join(' '), supName(r.p.supplierId), r.l && r.l.inspector].join(' ').toLowerCase().includes(q));
  }
  L.sort((a, b) => INSP_ORD[a.st] - INSP_ORD[b.st] || a.due.localeCompare(b.due) || a.p.partNo.localeCompare(b.p.partNo));
  // 차종별 묶음 — 부품은 한 번만: 전용 부품은 그 차종 아래, 공용(캐리오버) 부품은 '공용' 묶음에 두고 쓰는 차종을 옆에 표시
  if (f.model) L = L.filter((r) => r.ms.includes(f.model));
  const CO_G = '공용 (캐리오버)',
    groups = new Map();
  L.forEach((r) => {
    const mdl = r.co ? CO_G : r.ms[0] || '차종 미정';
    if (!groups.has(mdl)) groups.set(mdl, []);
    groups.get(mdl).push(r);
  });
  const gcmp = (a, b) => (a === CO_G ? -1 : b === CO_G ? 1 : kcmp(a, b));
  const models = [...new Set([...rows.flatMap((r) => r.ms), ...Object.keys(inspCycles())])].sort(kcmp);
  const msTxt = (ms) => (ms.length > 4 ? `${ms.slice(0, 4).join(' · ')} 외 ${ms.length - 4}` : ms.join(' · '));
  const kpi = (l, v, s, cls, fn) =>
    `<div class="kpi go ${v ? cls : 'z'}" onclick="${fn}"><div class="l">${l}</div><div class="v">${v}</div><div class="s">${s}</div></div>`;
  const row = ({ p, st, l, due, co, ms }) => `<tr class="${st === 'late' || st === 'ng' ? 'late' : ''}">
    <td>${inspBadge(st)}</td>
    <td class="mono"><a class="lk" onclick="inspHistory(${jsq(p.partNo)})"><b>${esc(p.partNo)}</b></a>${co ? ' <span class="bg mut" title="캐리오버 — 한 번 검사하면 쓰는 모든 차종에 반영">공용</span>' : ''}</td>
    <td>${esc(p.name || '')}${co ? `<br><span class="muted" style="font-size:12px" title="${esc(ms.join(' · '))}">${esc(msTxt(ms))}</span>` : ''}</td>
    <td>${esc(supName(p.supplierId))}</td>
    <td class="mono">${inspCycleOf(p)}개월${num(p.inspCycle) > 0 ? ' <span class="muted" title="차종 기본 주기 대신 이 부품에만 정한 주기">예외</span>' : ''}</td>
    <td>${l ? `<span class="mono">${esc(l.date)}</span> ${l.result === '불합격' ? '<span class="bg bad">불합격</span>' : '<span class="bg ok">합격</span>'}${l.inspector ? ` <span class="muted">${esc(l.inspector)}</span>` : ''}` : '<span class="muted">검사 기록 없음</span>'}</td>
    <td>${st === 'ng' ? `재검사 ${nxBadge(l.date)}` : nxBadge(due)}</td>
    <td class="noprint" style="white-space:nowrap">${RO ? '' : `<button class="b s p" onclick="editInsp(null,{partNo:${jsq(p.partNo)}})">검사 등록</button> `}<button class="b s" onclick="inspHistory(${jsq(p.partNo)})">이력 ${inspOf(p.partNo).length || ''}</button>${
      RO ? '' : ` <button class="b s" onclick="inspPartCycle(${jsq(p.partNo)})" title="이 부품에만 다른 주기를 정함">예외 주기</button>`
    }</td></tr>`;
  const grp = (mdl, rs) => {
    const c = num(inspCycles()[mdl]);
    return `<tr class="grp"><td colspan="8" style="background:#f3f5f8;font-weight:600;padding:8px 10px">${esc(mdl)} <span class="muted" style="font-weight:400">— ${
      mdl === CO_G ? '한 번 검사하면 쓰는 모든 차종에 반영 · 주기는 쓰는 차종 중 가장 짧은 것' : `기본 주기 ${c ? c + '개월' : '없음(부품 예외만)'}`
    } · 부품 ${rs.length}${rs.filter((r) => r.st === 'late' || r.st === 'ng').length ? ` · <span class="bg bad">지연 · 재검사 ${rs.filter((r) => r.st === 'late' || r.st === 'ng').length}</span>` : ''}${
      rs.filter((r) => r.st === 'soon' || r.st === 'none').length ? ` · <span class="bg warn">도래 ${rs.filter((r) => r.st === 'soon' || r.st === 'none').length}</span>` : ''
    }</span></td></tr>${rs.map(row).join('')}`;
  };
  return `<div class="row noprint" style="margin-bottom:12px;align-items:baseline"><h2 style="margin:0;font-size:22px">정기검사</h2><span class="muted" style="font-size:13px">협력사 부품 정기검사 — 차종별 기본 주기로 대상을 정하고, 캐리오버 부품은 한 번 검사로 쓰는 모든 차종에 반영합니다</span><span style="flex:1"></span>
    ${RO ? '' : '<button class="b" onclick="inspModelCycles()">차종 주기 설정</button><button class="b p" onclick="editInsp()">+ 검사 등록</button>'}</div>
  <div class="kpis">
    ${kpi('대상 부품', T.length, `차종 ${models.length}개 · 공용 ${rows.filter((r) => r.co).length}`, 'on', "state.ipf.status='';render()")}
    ${kpi('도래', n('soon', 'none'), `예정일 ${INSP_SOON}일 안 · 미검사`, 'warn', "state.ipf.status='due';render()")}
    ${kpi('지연', n('late'), '예정일이 지남', 'bad', "state.ipf.status='late';render()")}
    ${kpi('불합격 · 재검사', n('ng'), '최근 결과 불합격', 'bad', "state.ipf.status='ng';render()")}
    ${kpi(`${m} 검사`, inspAll().filter((r) => (r.date || '').startsWith(m)).length, '이번 달 검사 건수', 'ok', "state.ipf.status='';render()")}
  </div>
  <div class="card"><div class="row noprint" style="margin-bottom:8px">
    <select onchange="state.ipf.model=this.value;render()"><option value="">전체 차종</option>${models
      .map((x) => `<option value="${esc(x)}" ${f.model === x ? 'selected' : ''}>${esc(x)}</option>`)
      .join('')}</select>
    <select onchange="state.ipf.status=this.value;render()">${[
      ['', '전체 상태'],
      ['due', '도래 · 지연'],
      ['late', '지연'],
      ['ng', '불합격 · 재검사'],
      ['ok', '정상'],
    ]
      .map(([v, l]) => `<option value="${v}" ${f.status === v ? 'selected' : ''}>${l}</option>`)
      .join('')}</select>
    <span class="muted" style="font-size:12px">다음 예정일 = 최근 검사일 + 주기. 검사 기록이 없는 부품은 바로 도래로 봅니다</span>
    <span style="flex:1"></span><input placeholder="품번 · 품명 · 차종 · 협력사 · 검사자" value="${esc(f.q)}" oninput="state.ipf.q=this.value;deb(render)" style="width:220px"></div>
  <div class="tw"><table><thead><tr><th>상태</th><th>품번</th><th>품명</th><th>협력사</th><th>주기</th><th>최근 검사</th><th>다음 예정일</th><th class="noprint"></th></tr></thead><tbody>
  ${
    [...groups.entries()].sort((a, b) => gcmp(a[0], b[0])).map(([mdl, rs]) => grp(mdl, rs)).join('') ||
    `<tr><td colspan="8" class="muted" style="text-align:center;padding:28px">${
      T.length ? '조건에 맞는 부품이 없습니다.' : '정기검사 대상이 없습니다. ‘차종 주기 설정’ 에서 차종별 기본 주기를 정하면 그 차종의 부품이 대상이 됩니다.'
    }</td></tr>`
  }
  </tbody></table></div></div>`;
}

/* ---------------- 차종별 기본 주기 · 부품 예외 주기 ---------------- */
function inspModelCycles() {
  const c = inspCycles(),
    models = [...new Set([...db.parts.map((p) => p.model), ...Object.values(db.bom.fg || {}).map((x) => x.model), ...db.bom.rows.map((r) => r.model), ...Object.keys(c)])]
      .filter((m) => m && m !== INSP_CO)
      .sort(kcmp);
  openModal(
    '정기검사 차종별 기본 주기',
    `<div class="help" style="margin-bottom:8px">차종마다 기본 주기(개월)를 정하면 그 차종의 부품(기준정보의 차종 + BOM 에서 쓰는 부품)이 정기검사 대상이 됩니다. 비우면 그 차종은 대상이 아닙니다. 캐리오버(공용) 부품은 쓰는 차종 중 가장 짧은 주기를 따릅니다.</div>
    <div class="tw"><table><thead><tr><th>차종</th><th>부품 수</th><th>기본 주기 (개월)</th></tr></thead><tbody>${models
      .map((mdl) => {
        const nP = db.parts.filter((p) => inspModelsOf(p).includes(mdl)).length;
        return `<tr><td><b>${esc(mdl)}</b></td><td class="mono">${nP}</td><td><input type="number" min="1" max="120" name="cyc_${esc(mdl)}" data-model="${esc(mdl)}" value="${esc(c[mdl] || '')}" style="width:90px" placeholder="없음"></td></tr>`;
      })
      .join('') || '<tr><td colspan="3" class="muted">차종이 없습니다 — 기준정보의 부품 차종이나 BOM 을 먼저 넣으세요</td></tr>'}</tbody></table></div>`,
    [
      { label: '취소', fn: closeModal },
      { label: '저장', cls: 'p', fn: inspSaveModelCycles },
    ],
  );
}
function inspSaveModelCycles() {
  const out = {};
  document.querySelectorAll('#mf input[data-model]').forEach((el) => {
    const v = num(el.value);
    if (v > 0) out[el.dataset.model] = v;
  });
  db.settings.inspCycles = out;
  save();
  closeModal(true);
  go('insp');
  toast(`차종 ${Object.keys(out).length}개의 기본 주기를 저장했습니다 — 대상 부품 ${inspTargets().length}개`);
}
function inspPartCycle(partNo) {
  const p = partNo ? partByNo(partNo) : null;
  openModal(
    '부품 예외 주기',
    `<div class="fg">
    <label>품번 *<input name="partNo" data-combo="parts" autocomplete="off" value="${esc(partNo || '')}" placeholder="품번 · 품명 · 차종으로 검색"></label>
    <label>이 부품의 주기 (개월) <span class="muted" style="font-weight:normal">비우면 차종 기본 주기를 따름</span><input type="number" name="inspCycle" min="1" max="120" value="${esc((p && p.inspCycle) || '')}"></label>
  </div><div class="help">차종 기본 주기와 다르게 정해야 하는 부품만 여기서 적습니다. 기준정보 › 부품 수정의 '정기검사 주기' 칸과 같은 값입니다.</div>`,
    [
      { label: '취소', fn: closeModal },
      { label: '저장', cls: 'p', fn: inspSavePartCycle },
    ],
  );
}
function inspSavePartCycle() {
  const f = $('#mf'),
    p = partByNo(String(f.partNo.value || '').trim()),
    n = num(f.inspCycle.value);
  if (!p) {
    toast('기준정보에 있는 품번을 고르세요');
    f.partNo.focus();
    return;
  }
  p.inspCycle = n > 0 ? n : '';
  touch(p);
  save();
  closeModal(true);
  go('insp');
  toast(n > 0 ? `${inspPartLabel(p)} — ${n}개월 예외 주기를 정했습니다` : `${inspPartLabel(p)} — 예외 주기를 지웠습니다 (차종 기본 주기를 따름)`);
}
const inspAddTarget = () => inspPartCycle(); // 옛 이름
const inspSaveTarget = inspSavePartCycle;

/* ---------------- 이력 ---------------- */
const inspPh = {}; // 첨부 정보 (이름 · 작은 그림) — 다시 받지 않게
// 단품 정기검사 기본 항목 — 항목마다 결과 · 성적서 첨부. 전체 결과는 항목 중 하나라도 불합격이면 불합격
const INSP_ITEMS = [
  { k: 'look', l: '외관 · 치수' },
  { k: 'mat', l: '재질 성적서' },
  { k: 'hm', l: '중금속 성적서' },
];
const INSP_IS = ['합격', '불합격', '해당없음'];
const inspItems = (r) => {
  const o = {};
  INSP_ITEMS.forEach(({ k }) => {
    const x = (r && r.items && r.items[k]) || {};
    o[k] = { s: INSP_IS.includes(x.s) ? x.s : '', certDocs: Array.isArray(x.certDocs) ? x.certDocs : [] };
  });
  return o;
};
const inspResultOf = (items) => (Object.values(items).some((x) => x.s === '불합격') ? '불합격' : '합격');
const inspAllDocs = (r) => [...Object.values(inspItems(r)).flatMap((x) => x.certDocs), ...(r.reportDocs || [])];
const inspMark = (s) => (s === '합격' ? '<span class="bg ok">합격</span>' : s === '불합격' ? '<span class="bg bad">불합격</span>' : s === '해당없음' ? '<span class="bg mut">해당없음</span>' : '<span class="bg mut">-</span>');
const inspItemsHTML = (r) => INSP_ITEMS.map(({ k, l }) => `<span style="white-space:nowrap">${esc(l)} ${inspMark(inspItems(r)[k].s)}</span>`).join(' ');

/* ---------------- 이력 ---------------- */
function inspHistory(partNo) {
  const p = partByNo(partNo);
  if (!p) return;
  const L = inspOf(partNo),
    st = inspState(p);
  const row = (r) => {
    const d = r.defectId && db.defects.find((x) => x.id === r.defectId);
    return `<tr><td class="mono">${esc(r.date)}</td><td>${inspMark(r.result)}<div style="font-size:12px;margin-top:3px">${inspItemsHTML(r)}</div></td>
      <td>${esc(r.inspector || '')}</td><td>${nl(r.note || '')}</td>
      <td><span class="inspf" id="inspF-${esc(r.id)}">${inspAllDocs(r).length ? `<span class="muted">첨부 ${inspAllDocs(r).length}개</span>` : ''}</span></td>
      <td>${d ? `<a class="lk" onclick="editDefect(${jsq(d.id)})">${esc(defLabel(d))}</a>` : r.result === '불합격' && !RO ? `<button class="b s" onclick="inspToDefect(${jsq(r.id)})">불량 등록</button>` : ''}</td>
      <td class="noprint" style="white-space:nowrap">${RO ? '' : `<button class="b s" onclick="editInsp(${jsq(r.id)})">수정</button> <button class="b s d" onclick="delInsp(${jsq(r.id)})">삭제</button>`}</td></tr>`;
  };
  openModal(
    `${inspPartLabel(p)} — 정기검사 이력`,
    `<div class="row" style="margin-bottom:8px;gap:10px"><span>${inspBadge(st)}</span><span class="muted">${esc(inspModelLabel(p))} · 협력사 ${esc(supName(p.supplierId))} · 주기 ${inspCycleOf(p)}개월${num(p.inspCycle) > 0 ? '(예외)' : ''} · ${esc(inspNext(p).next)} ${nxBadge(inspNext(p).nextDate)}</span></div>
    <div class="tw"><table><thead><tr><th>검사일</th><th>결과 (외관 · 치수 / 재질 / 중금속)</th><th>검사자</th><th>비고</th><th>성적서 · 첨부</th><th>불량</th><th class="noprint"></th></tr></thead><tbody>${
      L.map(row).join('') || `<tr><td colspan="7" class="muted" style="text-align:center;padding:20px">검사 기록이 없습니다.</td></tr>`
    }</tbody></table></div>`,
    [{ label: '닫기', fn: closeModal }, ...(RO ? [] : [{ label: '검사 등록', cls: 'p', fn: () => editInsp(null, { partNo }) }])],
  );
  inspFilesFill(L);
}
// 이력 표의 첨부 칸을 항목별 이름 · 열기 링크로 채움
async function inspFilesFill(L) {
  const ids = L.flatMap(inspAllDocs),
    miss = ids.filter((i) => !inspPh[i]);
  if (!ids.length) return;
  if (miss.length) {
    try {
      (await photoGetMany(miss)).forEach((x) => (inspPh[x.id] = x));
    } catch (e) {}
  }
  const link = (rid, id) => {
    const x = inspPh[id];
    return x ? `<a class="lk" style="display:block" onclick="inspOpenFile(${jsq(rid)},${jsq(id)})">${isDocRec(x) ? docIcon(x) + ' ' : ''}${esc(x.name || x.caption || '파일')}</a>` : '';
  };
  L.forEach((r) => {
    const el = $('#inspF-' + r.id);
    if (!el) return;
    const it = inspItems(r);
    el.innerHTML =
      INSP_ITEMS.filter(({ k }) => it[k].certDocs.length)
        .map(({ k, l }) => `<div style="font-size:12px"><span class="muted">${esc(l)}</span>${it[k].certDocs.map((id) => link(r.id, id)).join('')}</div>`)
        .join('') + ((r.reportDocs || []).length ? `<div style="font-size:12px"><span class="muted">기타</span>${r.reportDocs.map((id) => link(r.id, id)).join('')}</div>` : '');
  });
}
function inspOpenFile(rid, id) {
  const r = inspById(rid),
    x = inspPh[id];
  if (!r || !x) return;
  if (isDocRec(x)) return docOpenRec(x);
  const imgs = inspAllDocs(r)
    .map((i) => inspPh[i])
    .filter((y) => y && !isDocRec(y));
  lbOpen(
    imgs,
    Math.max(
      0,
      imgs.findIndex((y) => y.id === id),
    ),
  );
}

/* ---------------- 등록 · 수정 ---------------- */
let inspPend = null; // 불합격 → 불량 등록 창을 열어 둔 검사 {id}
function editInsp(id, pre) {
  const r = id ? { ...inspById(id) } : { date: today(), inspector: czMe(), reportDocs: [], ...(pre || {}) };
  if (id && !inspById(id)) return;
  const it = inspItems(r);
  // 초안: 남길 기존 첨부 id(keep) · 새로 고른 File(files) — 항목별('' 은 기타). 파일은 저장할 때 올림
  const draft = { '': { keep: (r.reportDocs || []).slice(), files: [] } };
  INSP_ITEMS.forEach(({ k }) => (draft[k] = { keep: it[k].certDocs.slice(), files: [] }));
  state.inspDraft = draft;
  const p = partByNo(r.partNo || '');
  const fileIn = (k) => `<input type="file" multiple onchange="inspPickFiles(${jsq(k)},this.files);this.value=''" accept="image/*,.pdf,.xlsx,.xls,.docx,.doc,.pptx,.ppt,.hwp,.hwpx,.zip" style="font-size:12px"><div id="inspF_${k}" style="margin-top:4px"></div>`;
  openModal(
    id ? '정기검사 수정' : '정기검사 등록',
    `<div class="fg">
    <label>품번 *<input name="partNo" data-combo="parts" autocomplete="off" value="${esc(r.partNo || '')}" placeholder="품번 · 품명 · 차종으로 검색" onchange="inspPartFill()"></label>
    <label>품명 · 협력사<span id="inspPartInfo" class="muted" style="display:block;padding:6px 0">${p ? esc(`${p.name || ''} · ${supName(p.supplierId)} · ${inspModelLabel(p)}${inspCycleOf(p) ? ` · 주기 ${inspCycleOf(p)}개월` : ' · 주기 미정'}`) : '품번을 고르세요'}</span></label>
    <label>검사일 *<input type="date" name="date" value="${esc(r.date)}" max="${today()}"></label>
    <label>검사자<input name="inspector" list="dlOwners" value="${esc(r.inspector || '')}"></label>
    <label class="full">검사 항목 <span class="muted" style="font-weight:normal">단품 기본 항목 — 항목마다 결과와 성적서를 남깁니다. 하나라도 불합격이면 전체 불합격</span>
    <div class="tw" style="margin-top:4px"><table><thead><tr><th style="width:140px">항목</th><th style="width:120px">결과</th><th>성적서 · 첨부</th></tr></thead><tbody>${INSP_ITEMS.map(
      ({ k, l }) => `<tr><td><b>${esc(l)}</b></td><td><select name="it_${k}">${opts(INSP_IS, it[k].s || '합격')}</select></td><td>${fileIn(k)}</td></tr>`,
    ).join('')}</tbody></table></div></label>
    <label class="full">비고 (측정 요약 · 불합격 내용)<textarea name="note" placeholder="예: 외경 12.02 (규격 12±0.05) · 재질 SPCC 성적서 2026-11 · 중금속 Pb 미검출">${esc(r.note || '')}</textarea></label>
    <label class="full">기타 첨부${fileIn('')}</label>
  </div>`,
    [
      { label: '취소', fn: closeModal },
      { label: '저장', cls: 'p', fn: () => saveInsp(id) },
    ],
  );
  inspDraftFill();
}
function inspPartFill() {
  const f = $('#mf'),
    p = f && f.partNo ? partByNo(String(f.partNo.value || '').trim()) : null,
    el = $('#inspPartInfo');
  if (el) el.textContent = p ? `${p.name || ''} · ${supName(p.supplierId)} · ${inspModelLabel(p)}${inspCycleOf(p) ? ` · 주기 ${inspCycleOf(p)}개월` : ' · 주기 미정 (저장하면 이 부품만 12개월 예외 주기로 정함)'}` : '기준정보에 있는 품번을 고르세요';
}
function inspPickFiles(k, files) {
  const d = state.inspDraft;
  if (!d || !d[k]) return;
  for (const f of files) d[k].files.push(f);
  mfDirty = true;
  inspDraftFill();
}
function inspRmFile(k, kind, idx) {
  const d = state.inspDraft;
  if (!d || !d[k]) return;
  (kind === 'keep' ? d[k].keep : d[k].files).splice(idx, 1);
  mfDirty = true;
  inspDraftFill();
}
async function inspDraftFill() {
  const d = state.inspDraft;
  if (!d) return;
  const miss = Object.values(d)
    .flatMap((x) => x.keep)
    .filter((i) => !inspPh[i]);
  if (miss.length) {
    try {
      (await photoGetMany(miss)).forEach((x) => (inspPh[x.id] = x));
    } catch (e) {}
  }
  if (state.inspDraft !== d) return;
  const line = (name, js) => `<div class="row" style="gap:6px;font-size:12px"><span>${name}</span><a class="lk muted" onclick="${js}">빼기</a></div>`;
  Object.keys(d).forEach((k) => {
    const bx = $('#inspF_' + k);
    if (!bx) return;
    const html =
      d[k].keep.map((id, i) => line(esc((inspPh[id] && (inspPh[id].name || inspPh[id].caption)) || '첨부'), `inspRmFile(${jsq(k)},'keep',${i})`)).join('') +
      d[k].files.map((f, i) => line(esc(f.name) + ' <span class="muted">(새 파일)</span>', `inspRmFile(${jsq(k)},'new',${i})`)).join('');
    bx.innerHTML = html;
  });
}
async function saveInsp(id) {
  const f = $('#mf'),
    d = state.inspDraft || {},
    g = (k) => (f[k] ? String(f[k].value || '').trim() : '');
  const need = (ok, msg, el) => {
    if (ok) return true;
    toast(msg);
    if (f[el]) f[el].focus();
    return false;
  };
  const o = { partNo: g('partNo'), date: g('date'), inspector: g('inspector'), note: g('note') };
  const p = partByNo(o.partNo);
  if (!need(p, '기준정보에 있는 품번을 고르세요', 'partNo')) return;
  if (!need(o.date, '검사일을 입력하세요', 'date')) return;
  if (!need(o.date <= today(), '검사일은 오늘 이후일 수 없습니다', 'date')) return;
  // 새 첨부 저장 (항목별 · 기타)
  const toRecs = async (files) => {
    const recs = [];
    for (const file of files || []) {
      try {
        const x = (file.type || '').startsWith('image/') ? await attImgRec(file) : await attDocRec(file, 20);
        if (x) recs.push(x);
      } catch (e) {
        toast(e.message);
      }
    }
    return recs;
  };
  const items = {},
    newRecs = [];
  for (const { k } of INSP_ITEMS) {
    const recs = await toRecs(d[k] && d[k].files);
    newRecs.push(...recs);
    items[k] = { s: INSP_IS.includes(g('it_' + k)) ? g('it_' + k) : '합격', certDocs: [...((d[k] && d[k].keep) || []), ...recs.map((x) => x.id)] };
  }
  const other = await toRecs(d[''] && d[''].files);
  newRecs.push(...other);
  const reportDocs = [...((d[''] && d[''].keep) || []), ...other.map((x) => x.id)];
  if (newRecs.length) {
    newRecs.forEach((x) => (inspPh[x.id] = x));
    attStore(newRecs, '성적서');
  }
  const result = inspResultOf(items);
  const before = id ? null : inspLast(p); // 새 검사 직전의 최근 기록 — 불합격 뒤 재검사인지 보려고
  let r;
  if (id) {
    r = inspById(id);
    if (!r) {
      toast('이 검사 기록을 찾을 수 없습니다');
      return;
    }
    const keepIds = new Set([...Object.values(items).flatMap((x) => x.certDocs), ...reportDocs]),
      gone = inspAllDocs(r).filter((i) => !keepIds.has(i));
    if (gone.length) attDrop(gone);
    Object.assign(r, o, { result, items, reportDocs });
  } else {
    r = { id: uid(), ...o, result, items, reportDocs, createdAt: now() };
    inspAll().push(r);
  }
  if (!inspCycleOf(p)) {
    p.inspCycle = 12; // 주기가 없던 부품을 검사하면 이 부품만 12개월 예외 주기로 대상에 넣음
    touch(p);
  }
  if (o.inspector && !db.settings.owners.includes(o.inspector)) db.settings.owners.push(o.inspector);
  state.inspDraft = null;
  touch(r);
  save();
  closeModal(true);
  render();
  toast(`${inspPartLabel(p)} 정기검사 ${result}${result === '합격' ? ` — 다음 예정일 ${inspDue(p)}` : ' — 재검사가 필요합니다'}`);
  // 불합격 뒤 재검사 합격 — 그 불합격의 NCR 이 아직 열려 있으면 유효성 검증으로 이어 줌
  const bn = before && before.result === '불합격' && result === '합격' ? inspNcrOf(before) : null;
  if (bn && ncrStatus(bn) !== '종결')
    offerAction(`재검사 합격 — ${bn.no} 유효성 검증을 입력하세요`, 'NCR 유효성 검증', () => {
      editNcr(bn.id);
      ncrTab('c');
    });
  if (result === '불합격' && !r.defectId && (await askConfirm({ title: '불량 등록', msg: '불합격 내용을 불량으로 등록할까요?', items: [esc(inspPartLabel(p)), esc(inspFailText(r))].filter(Boolean), ok: '불량 등록' })))
    inspToDefect(r.id);
}
// 불합격 항목 이름 + 비고
const inspFailText = (r) => {
  const it = inspItems(r),
    ng = INSP_ITEMS.filter(({ k }) => it[k].s === '불합격').map(({ l }) => l);
  return [ng.length ? ng.join(' · ') + ' 불합격' : '', r.note || ''].filter(Boolean).join(' — ');
};
// 불합격 검사 → 불량 등록 창 (품번 · 협력사 · 내용을 채움). 저장되면 inspAfterDefect 가 연결
function inspToDefect(id) {
  const r = inspById(id),
    p = r && partByNo(r.partNo);
  if (!r || !p || r.result !== '불합격' || r.defectId) return;
  const it = inspItems(r),
    chem = it.hm.s === '불합격' || it.mat.s === '불합격'; // 재질 · 중금속 불합격은 법규 · 안전 영향 — 심각도 영향도를 최고로
  editDefect(null, null, {
    ...(chem ? { sev: { impact: 4 } } : {}),
    date: r.date,
    source: '정기검사',
    partNo: p.partNo,
    partName: p.name || '',
    supplierId: p.supplierId || '',
    model: p.model || '',
    desc: `정기검사 불합격${inspFailText(r) ? ' — ' + inspFailText(r) : ''}`,
    owner: r.inspector || czMe(),
    resp: '협력사',
  });
  inspPend = { id: r.id };
}
function inspAfterDefect(d) {
  const ip = inspPend;
  inspPend = null;
  if (!ip) return '';
  const r = inspById(ip.id);
  if (!r) return '';
  r.defectId = d.id;
  touch(r);
  save();
  return '정기검사 기록';
}
async function delInsp(id) {
  const r = inspById(id);
  if (!r) return;
  const ph = inspAllDocs(r);
  const ld = r.defectId && db.defects.find((x) => x.id === r.defectId),
    ln = inspNcrOf(r);
  if (
    !(await askConfirm({
      title: '검사 기록을 삭제할까요?',
      items: [
        `${esc(r.partNo)} · ${esc(r.date)} · ${esc(r.result)}`,
        ph.length ? `첨부 ${ph.length}개 함께 삭제` : '',
        ld ? `연결된 불량 ${esc(defLabel(ld))}${ln ? ` · NCR ${esc(ln.no)}` : ''} — 불량 · NCR 은 지워지지 않고 남습니다` : '',
        r.result === '불합격' ? '이 불합격 기록을 지우면 정기검사 상태가 이전 검사 기준으로 돌아갑니다' : '',
      ].filter(Boolean),
    }))
  )
    return;
  const snap = await takeSnap(ph);
  attDrop(ph);
  removeRec('inspections', id);
  if ($('#modal').classList.contains('on')) closeModal(true);
  save();
  render();
  offerUndo(snap, `${r.partNo} ${r.date} 정기검사 기록을 삭제했습니다`);
}

/* ---------------- 대시보드 할 일 · 진행 현황용 ---------------- */
function inspDashItems() {
  const L = [],
    T = inspTargets()
      .map((p) => ({ p, st: inspState(p), due: inspDue(p) }))
      .filter((r) => r.st !== 'ok')
      .sort((a, b) => INSP_ORD[a.st] - INSP_ORD[b.st] || a.due.localeCompare(b.due));
  T.slice(0, 8).forEach(({ p, st, due }) => {
    const l = inspLast(p),
      when = st === 'ng' ? `${l.date} 불합격 — 재검사` : `예정 ${due}${st === 'late' ? ` (D+${diffDays(due, today())})` : st === 'none' ? ' · 검사 기록 없음' : ''}`;
    L.push(
      `<li><span class="bg ${INSP_ST[st][0]}">${st === 'late' ? '정기검사 지연' : st === 'ng' ? '재검사 필요' : '정기검사 도래'}</span> <a class="lk" onclick="inspHistory(${jsq(p.partNo)})">${esc(inspPartLabel(p))}</a> — ${esc(inspModelLabel(p))} · ${esc(when)} · 주기 ${inspCycleOf(p)}개월${
        RO ? '' : ` <button class="b s noprint" onclick="editInsp(null,{partNo:${jsq(p.partNo)}})">검사 등록</button>`
      }</li>`,
    );
  });
  if (T.length > 8) L.push(`<li class="muted">정기검사 외 ${T.length - 8}건 — <a class="lk" onclick="go('insp')">정기검사 화면</a></li>`);
  return L.join('');
}
