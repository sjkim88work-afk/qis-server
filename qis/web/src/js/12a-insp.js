/* ================= 정기검사 (협력사 부품 정기검사) =================
   · 주기는 부품 기준정보의 inspCycle(개월). 주기가 있는 부품만 대상
   · 검사 기록은 db.inspections: {id, partNo, date, result('합격'|'불합격'), inspector, note, reportDocs:[첨부 id], defectId?}
   · 다음 예정일 = 최근 검사일 + 주기 (검사 기록이 없으면 오늘 → 바로 도래). 저장하지 않고 화면에서 계산 */
const INSP_SOON = 30; // 예정일이 이 안이면 '도래'
const inspAll = () => db.inspections || (db.inspections = []);
const inspById = (id) => inspAll().find((r) => r.id === id);
const inspOf = (partNo) =>
  inspAll()
    .filter((r) => r.partNo === partNo)
    .sort((a, b) => (b.date || '').localeCompare(a.date || '') || String(b.createdAt || '').localeCompare(String(a.createdAt || '')));
const inspTargets = () => db.parts.filter((p) => num(p.inspCycle) > 0).sort((a, b) => (a.partNo || '').localeCompare(b.partNo || ''));
const inspLast = (p) => inspOf(p.partNo)[0] || null;
const inspDue = (p) => {
  const l = inspLast(p);
  return l && l.date ? addMonths(l.date, num(p.inspCycle)) : today();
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
// 다음 할 일: 불합격이면 재검사(불합격 날부터 바로), 아니면 주기에 따른 다음 검사
const inspNext = (p) => {
  const l = inspLast(p);
  return l && l.result === '불합격' ? { next: '재검사', nextDate: l.date } : { next: '정기검사', nextDate: inspDue(p) };
};
const INSP_ST = { late: ['bad', '지연'], ng: ['bad', '불합격 · 재검사'], none: ['warn', '미검사'], soon: ['warn', '도래'], ok: ['ok', '정상'] };
const INSP_ORD = { late: 0, ng: 1, none: 2, soon: 3, ok: 4 };
const inspBadge = (s) => `<span class="bg ${INSP_ST[s][0]}">${INSP_ST[s][1]}</span>`;
const inspLateN = () => inspTargets().filter((p) => ['late', 'ng'].includes(inspState(p))).length;
const inspSoonN = () => inspTargets().filter((p) => ['soon', 'none'].includes(inspState(p))).length;
const inspPartLabel = (p) => `${p.partNo} ${p.name || ''}`.trim();

/* ---------------- 목록 ---------------- */
function renderInsp() {
  const f = (state.ipf = state.ipf || { status: '', q: '' }),
    T = inspTargets(),
    m = today().slice(0, 7),
    rows = T.map((p) => ({ p, st: inspState(p), l: inspLast(p), due: inspDue(p) }));
  const n = (...ks) => rows.filter((r) => ks.includes(r.st)).length;
  let L = rows;
  if (f.status === 'due') L = L.filter((r) => ['late', 'ng', 'none', 'soon'].includes(r.st));
  else if (f.status) L = L.filter((r) => r.st === f.status);
  if (f.q) {
    const q = f.q.toLowerCase();
    L = L.filter((r) => [r.p.partNo, r.p.name, r.p.model, supName(r.p.supplierId), r.l && r.l.inspector].join(' ').toLowerCase().includes(q));
  }
  L.sort((a, b) => INSP_ORD[a.st] - INSP_ORD[b.st] || a.due.localeCompare(b.due) || a.p.partNo.localeCompare(b.p.partNo));
  const kpi = (l, v, s, cls, fn) =>
    `<div class="kpi go ${v ? cls : 'z'}" onclick="${fn}"><div class="l">${l}</div><div class="v">${v}</div><div class="s">${s}</div></div>`;
  return `<div class="row noprint" style="margin-bottom:12px;align-items:baseline"><h2 style="margin:0;font-size:22px">정기검사</h2><span class="muted" style="font-size:13px">협력사 부품 정기검사 — 주기가 지난 부품을 챙기고 검사 결과 · 성적서를 남깁니다</span><span style="flex:1"></span>
    ${RO ? '' : '<button class="b" onclick="inspAddTarget()">대상 부품 추가</button><button class="b p" onclick="editInsp()">+ 검사 등록</button>'}</div>
  <div class="kpis">
    ${kpi('대상 부품', T.length, '주기를 정한 부품', 'on', "state.ipf.status='';render()")}
    ${kpi('도래', n('soon', 'none'), `예정일 ${INSP_SOON}일 안 · 미검사`, 'warn', "state.ipf.status='due';render()")}
    ${kpi('지연', n('late'), '예정일이 지남', 'bad', "state.ipf.status='late';render()")}
    ${kpi('불합격 · 재검사', n('ng'), '최근 결과 불합격', 'bad', "state.ipf.status='ng';render()")}
    ${kpi(`${m} 검사`, inspAll().filter((r) => (r.date || '').startsWith(m)).length, '이번 달 검사 건수', 'ok', "state.ipf.status='';render()")}
  </div>
  <div class="card"><div class="row noprint" style="margin-bottom:8px">
    <select onchange="state.ipf.status=this.value;render()">${[
      ['', '전체'],
      ['due', '도래 · 지연'],
      ['late', '지연'],
      ['ng', '불합격 · 재검사'],
      ['ok', '정상'],
    ]
      .map(([v, l]) => `<option value="${v}" ${f.status === v ? 'selected' : ''}>${l}</option>`)
      .join('')}</select>
    <span class="muted" style="font-size:12px">다음 예정일 = 최근 검사일 + 주기. 검사 기록이 없는 부품은 바로 도래로 봅니다</span>
    <span style="flex:1"></span><input placeholder="품번 · 품명 · 협력사 · 검사자" value="${esc(f.q)}" oninput="state.ipf.q=this.value;deb(render)" style="width:220px"></div>
  <div class="tw"><table><thead><tr><th>상태</th><th>품번</th><th>품명</th><th>협력사</th><th>주기</th><th>최근 검사</th><th>다음 예정일</th><th class="noprint"></th></tr></thead><tbody>
  ${
    L.map(
      ({ p, st, l, due }) => `<tr class="${st === 'late' || st === 'ng' ? 'late' : ''}">
    <td>${inspBadge(st)}</td>
    <td class="mono"><a class="lk" onclick="inspHistory(${jsq(p.partNo)})"><b>${esc(p.partNo)}</b></a></td>
    <td>${esc(p.name || '')}${p.model ? `<br><span class="muted" style="font-size:12px">${esc(p.model)}</span>` : ''}</td>
    <td>${esc(supName(p.supplierId))}</td>
    <td class="mono">${num(p.inspCycle)}개월</td>
    <td>${l ? `<span class="mono">${esc(l.date)}</span> ${l.result === '불합격' ? '<span class="bg bad">불합격</span>' : '<span class="bg ok">합격</span>'}${l.inspector ? ` <span class="muted">${esc(l.inspector)}</span>` : ''}` : '<span class="muted">검사 기록 없음</span>'}</td>
    <td>${st === 'ng' ? `재검사 ${nxBadge(l.date)}` : nxBadge(due)}</td>
    <td class="noprint" style="white-space:nowrap">${RO ? '' : `<button class="b s p" onclick="editInsp(null,{partNo:${jsq(p.partNo)}})">검사 등록</button> `}<button class="b s" onclick="inspHistory(${jsq(p.partNo)})">이력 ${inspOf(p.partNo).length || ''}</button>${
      RO ? '' : ` <button class="b s" onclick="editPart(${jsq(p.id)})" title="주기 · 부품 정보 수정">주기</button>`
    }</td></tr>`,
    ).join('') ||
    `<tr><td colspan="8" class="muted" style="text-align:center;padding:28px">${
      T.length ? '조건에 맞는 부품이 없습니다.' : '정기검사 대상 부품이 없습니다. ‘대상 부품 추가’ 로 부품과 주기를 정하세요.'
    }</td></tr>`
  }
  </tbody></table></div></div>`;
}

/* ---------------- 대상 부품 (주기) ---------------- */
function inspAddTarget() {
  openModal(
    '정기검사 대상 부품 추가',
    `<div class="fg">
    <label>품번 *<input name="partNo" data-combo="parts" autocomplete="off" placeholder="품번 · 품명 · 차종으로 검색"></label>
    <label>주기 (개월) *<input type="number" name="inspCycle" min="1" max="120" value="12"></label>
  </div><div class="help">주기는 부품 기준정보에 저장되며 기준정보 › 부품 수정에서도 바꿀 수 있습니다.</div>`,
    [
      { label: '취소', fn: closeModal },
      { label: '추가', cls: 'p', fn: inspSaveTarget },
    ],
  );
}
function inspSaveTarget() {
  const f = $('#mf'),
    p = partByNo(String(f.partNo.value || '').trim()),
    n = num(f.inspCycle.value);
  if (!p) {
    toast('기준정보에 있는 품번을 고르세요');
    f.partNo.focus();
    return;
  }
  if (!(n > 0)) {
    toast('주기를 개월 수로 입력하세요');
    f.inspCycle.focus();
    return;
  }
  p.inspCycle = n;
  touch(p);
  save();
  closeModal(true);
  go('insp');
  toast(`${inspPartLabel(p)} — ${n}개월 주기로 정기검사 대상에 넣었습니다`);
}

/* ---------------- 이력 ---------------- */
const inspPh = {}; // 첨부 정보 (이름 · 작은 그림) — 다시 받지 않게
function inspHistory(partNo) {
  const p = partByNo(partNo);
  if (!p) return;
  const L = inspOf(partNo),
    st = inspState(p);
  const row = (r) => {
    const d = r.defectId && db.defects.find((x) => x.id === r.defectId);
    return `<tr><td class="mono">${esc(r.date)}</td><td>${r.result === '불합격' ? '<span class="bg bad">불합격</span>' : '<span class="bg ok">합격</span>'}</td>
      <td>${esc(r.inspector || '')}</td><td>${nl(r.note || '')}</td>
      <td><span class="inspf" id="inspF-${esc(r.id)}">${(r.reportDocs || []).length ? `<span class="muted">첨부 ${r.reportDocs.length}개</span>` : ''}</span></td>
      <td>${d ? `<a class="lk" onclick="editDefect(${jsq(d.id)})">${esc(defLabel(d))}</a>` : r.result === '불합격' && !RO ? `<button class="b s" onclick="inspToDefect(${jsq(r.id)})">불량 등록</button>` : ''}</td>
      <td class="noprint" style="white-space:nowrap">${RO ? '' : `<button class="b s" onclick="editInsp(${jsq(r.id)})">수정</button> <button class="b s d" onclick="delInsp(${jsq(r.id)})">삭제</button>`}</td></tr>`;
  };
  openModal(
    `${inspPartLabel(p)} — 정기검사 이력`,
    `<div class="row" style="margin-bottom:8px;gap:10px"><span>${inspBadge(st)}</span><span class="muted">협력사 ${esc(supName(p.supplierId))} · 주기 ${num(p.inspCycle)}개월 · ${esc(inspNext(p).next)} ${nxBadge(inspNext(p).nextDate)}</span></div>
    <div class="tw"><table><thead><tr><th>검사일</th><th>결과</th><th>검사자</th><th>비고</th><th>성적서</th><th>불량</th><th class="noprint"></th></tr></thead><tbody>${
      L.map(row).join('') || `<tr><td colspan="7" class="muted" style="text-align:center;padding:20px">검사 기록이 없습니다.</td></tr>`
    }</tbody></table></div>`,
    [{ label: '닫기', fn: closeModal }, ...(RO ? [] : [{ label: '검사 등록', cls: 'p', fn: () => editInsp(null, { partNo }) }])],
  );
  inspFilesFill(L);
}
// 이력 표의 첨부 칸을 이름 · 열기 링크로 채움
async function inspFilesFill(L) {
  const ids = L.flatMap((r) => r.reportDocs || []),
    miss = ids.filter((i) => !inspPh[i]);
  if (!ids.length) return;
  if (miss.length) {
    try {
      (await photoGetMany(miss)).forEach((x) => (inspPh[x.id] = x));
    } catch (e) {}
  }
  L.forEach((r) => {
    const el = $('#inspF-' + r.id);
    if (!el) return;
    const items = (r.reportDocs || [])
      .map((id) => {
        const x = inspPh[id];
        if (!x) return '';
        return `<a class="lk" style="display:block" onclick="inspOpenFile(${jsq(r.id)},${jsq(id)})">${isDocRec(x) ? docIcon(x) + ' ' : ''}${esc(x.name || x.caption || '파일')}</a>`;
      })
      .join('');
    el.innerHTML = items;
  });
}
function inspOpenFile(rid, id) {
  const r = inspById(rid),
    x = inspPh[id];
  if (!r || !x) return;
  if (isDocRec(x)) return docOpenRec(x);
  const imgs = (r.reportDocs || []).map((i) => inspPh[i]).filter((y) => y && !isDocRec(y));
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
  const r = id ? { ...inspById(id) } : { date: today(), result: '합격', inspector: czMe(), reportDocs: [], ...(pre || {}) };
  if (id && !inspById(id)) return;
  state.inspDraft = { keep: (r.reportDocs || []).slice(), files: [] }; // keep: 남길 기존 첨부 id · files: 새로 고른 File (저장할 때 올림)
  const p = partByNo(r.partNo || '');
  openModal(
    id ? '정기검사 수정' : '정기검사 등록',
    `<div class="fg">
    <label>품번 *<input name="partNo" data-combo="parts" autocomplete="off" value="${esc(r.partNo || '')}" placeholder="품번 · 품명 · 차종으로 검색" onchange="inspPartFill()"></label>
    <label>품명 · 협력사<span id="inspPartInfo" class="muted" style="display:block;padding:6px 0">${p ? esc(`${p.name || ''} · ${supName(p.supplierId)}${num(p.inspCycle) ? ` · 주기 ${num(p.inspCycle)}개월` : ' · 주기 미정'}`) : '품번을 고르세요'}</span></label>
    <label>검사일 *<input type="date" name="date" value="${esc(r.date)}" max="${today()}"></label>
    <label>결과 *<select name="result">${opts(['합격', '불합격'], r.result || '합격')}</select></label>
    <label>검사자<input name="inspector" list="dlOwners" value="${esc(r.inspector || '')}"></label>
    <label class="full">비고 (검사 항목 · 측정 요약 · 불합격 내용)<textarea name="note" placeholder="예: 치수 12항목 · 외관 · 재질 성적서 확인">${esc(r.note || '')}</textarea></label>
    <label class="full">성적서 · 첨부<input type="file" multiple onchange="inspPickFiles(this.files);this.value=''" accept="image/*,.pdf,.xlsx,.xls,.docx,.doc,.pptx,.ppt,.hwp,.hwpx,.zip"><div id="inspFiles" style="margin-top:6px"></div></label>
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
  if (el) el.textContent = p ? `${p.name || ''} · ${supName(p.supplierId)}${num(p.inspCycle) ? ` · 주기 ${num(p.inspCycle)}개월` : ' · 주기 미정 (저장하면 12개월로 정함)'}` : '기준정보에 있는 품번을 고르세요';
}
function inspPickFiles(files) {
  const d = state.inspDraft;
  if (!d) return;
  for (const f of files) d.files.push(f);
  mfDirty = true;
  inspDraftFill();
}
function inspRmFile(kind, k) {
  const d = state.inspDraft;
  if (!d) return;
  (kind === 'keep' ? d.keep : d.files).splice(k, 1);
  mfDirty = true;
  inspDraftFill();
}
async function inspDraftFill() {
  const d = state.inspDraft,
    bx = $('#inspFiles');
  if (!d || !bx) return;
  const miss = d.keep.filter((i) => !inspPh[i]);
  if (miss.length) {
    try {
      (await photoGetMany(miss)).forEach((x) => (inspPh[x.id] = x));
    } catch (e) {}
  }
  if (state.inspDraft !== d || !$('#inspFiles')) return;
  const line = (name, js) => `<div class="row" style="gap:6px;font-size:13px"><span>${name}</span><a class="lk muted" onclick="${js}">빼기</a></div>`;
  const html =
    d.keep.map((id, k) => line(esc((inspPh[id] && (inspPh[id].name || inspPh[id].caption)) || '첨부'), `inspRmFile('keep',${k})`)).join('') +
    d.files.map((f, k) => line(esc(f.name) + ' <span class="muted">(새 파일)</span>', `inspRmFile('new',${k})`)).join('');
  bx.innerHTML = html || '<span class="muted" style="font-size:12px">첨부 없음</span>';
}
async function saveInsp(id) {
  const f = $('#mf'),
    d = state.inspDraft,
    g = (k) => (f[k] ? String(f[k].value || '').trim() : '');
  const o = { partNo: g('partNo'), date: g('date'), result: g('result') === '불합격' ? '불합격' : '합격', inspector: g('inspector'), note: g('note') };
  const need = (ok, msg, el) => {
    if (ok) return true;
    toast(msg);
    if (f[el]) f[el].focus();
    return false;
  };
  const p = partByNo(o.partNo);
  if (!need(p, '기준정보에 있는 품번을 고르세요', 'partNo')) return;
  if (!need(o.date, '검사일을 입력하세요', 'date')) return;
  if (!need(o.date <= today(), '검사일은 오늘 이후일 수 없습니다', 'date')) return;
  // 새 첨부 저장
  const recs = [];
  for (const file of (d && d.files) || []) {
    try {
      const x = (file.type || '').startsWith('image/') ? await attImgRec(file) : await attDocRec(file, 20);
      if (x) recs.push(x);
    } catch (e) {
      toast(e.message);
    }
  }
  if (recs.length) {
    recs.forEach((x) => (inspPh[x.id] = x));
    attStore(recs, '성적서');
  }
  const docs = [...((d && d.keep) || []), ...recs.map((x) => x.id)];
  let r;
  if (id) {
    r = inspById(id);
    if (!r) {
      toast('이 검사 기록을 찾을 수 없습니다');
      return;
    }
    const gone = (r.reportDocs || []).filter((i) => !docs.includes(i));
    if (gone.length) attDrop(gone);
    Object.assign(r, o, { reportDocs: docs });
  } else {
    r = { id: uid(), ...o, reportDocs: docs, createdAt: now() };
    inspAll().push(r);
  }
  if (!num(p.inspCycle)) {
    p.inspCycle = 12; // 주기가 없던 부품을 검사하면 12개월 주기 대상으로 넣음
    touch(p);
  }
  if (o.inspector && !db.settings.owners.includes(o.inspector)) db.settings.owners.push(o.inspector);
  state.inspDraft = null;
  touch(r);
  save();
  closeModal(true);
  render();
  toast(`${inspPartLabel(p)} 정기검사 ${o.result}${o.result === '합격' ? ` — 다음 예정일 ${inspDue(p)}` : ' — 재검사가 필요합니다'}`);
  if (o.result === '불합격' && !r.defectId && (await askConfirm({ title: '불량 등록', msg: '불합격 내용을 불량으로 등록할까요?', items: [esc(inspPartLabel(p)), esc(o.note || '')].filter(Boolean), ok: '불량 등록' })))
    inspToDefect(r.id);
}
// 불합격 검사 → 불량 등록 창 (품번 · 협력사 · 내용을 채움). 저장되면 inspAfterDefect 가 연결
function inspToDefect(id) {
  const r = inspById(id),
    p = r && partByNo(r.partNo);
  if (!r || !p || r.result !== '불합격' || r.defectId) return;
  inspPend = { id: r.id };
  editDefect(null, null, {
    date: r.date,
    source: '정기검사',
    partNo: p.partNo,
    partName: p.name || '',
    supplierId: p.supplierId || '',
    model: p.model || '',
    desc: `정기검사 불합격${r.note ? ' — ' + r.note : ''}`,
    owner: r.inspector || czMe(),
    resp: '협력사',
  });
}
function inspAfterDefect(d) {
  const ip = inspPend;
  inspPend = null;
  if (!ip) return;
  const r = inspById(ip.id);
  if (!r) return;
  r.defectId = d.id;
  touch(r);
  save();
  toast('불량을 정기검사 기록에 연결했습니다');
}
async function delInsp(id) {
  const r = inspById(id);
  if (!r) return;
  const ph = r.reportDocs || [];
  if (!(await askConfirm({ title: '검사 기록을 삭제할까요?', items: [`${esc(r.partNo)} · ${esc(r.date)} · ${esc(r.result)}`, ph.length ? `첨부 ${ph.length}개 함께 삭제` : ''].filter(Boolean) })))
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
      `<li><span class="bg ${INSP_ST[st][0]}">${st === 'late' ? '정기검사 지연' : st === 'ng' ? '재검사 필요' : '정기검사 도래'}</span> <a class="lk" onclick="inspHistory(${jsq(p.partNo)})">${esc(inspPartLabel(p))}</a> — ${esc(when)} · 주기 ${num(p.inspCycle)}개월${
        RO ? '' : ` <button class="b s noprint" onclick="editInsp(null,{partNo:${jsq(p.partNo)}})">검사 등록</button>`
      }</li>`,
    );
  });
  if (T.length > 8) L.push(`<li class="muted">정기검사 외 ${T.length - 8}건 — <a class="lk" onclick="go('insp')">정기검사 화면</a></li>`);
  return L.join('');
}
