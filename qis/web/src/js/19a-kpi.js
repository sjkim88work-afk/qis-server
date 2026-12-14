/* ================= KPI 관리 =================
   · 자동 KPI: QIS 데이터로 매달 계산 (수입 PPM · 고객 클레임 · 불량 · 실패비용 · NCR 종결 일수 · 대책서 기한 내 회신율 · 정기검사 합격률)
   · 직접 입력 KPI: 사용자가 만든 지표. 월별 실적을 손으로 넣음
   · 둘 다 연도별 목표를 넣고, 달마다 · 연간 달성 여부를 봄
   · 저장 위치: db.settings.kpi = { targets: {연도: {KPI 키: 목표}}, custom: [{id, name, unit, dir, agg}], vals: {KPI 키: {'YYYY-MM': 값}} }
     설정 문서 하나에 들어가므로 서버 · 백업 · SQLite 내보내기의 구조를 바꾸지 않음 */
const KPI_DIR = { down: '낮을수록 좋음', up: '높을수록 좋음' };
const KPI_AGG = { sum: '합계', avg: '평균', last: '마지막 달' };
function kpiCfg() {
  let k = db.settings.kpi;
  if (!k || typeof k !== 'object' || Array.isArray(k)) k = db.settings.kpi = {};
  if (!k.targets || typeof k.targets !== 'object' || Array.isArray(k.targets)) k.targets = {};
  if (!Array.isArray(k.custom)) k.custom = [];
  if (!k.vals || typeof k.vals !== 'object' || Array.isArray(k.vals)) k.vals = {};
  return k;
}
const inM = (s, m) => (s || '').startsWith(m);
/* 자동 KPI: part(m) 는 그 달의 {a, b}. 값 = kind 'sum' 이면 a, 'ratio' 이면 a ÷ b × k (b 가 0 이면 값 없음).
   연간 값도 같은 식 — 열두 달의 a · b 를 더해서 계산 (달별 비율의 평균이 아님) */
const KPI_AUTO = [
  {
    key: 'ppm',
    name: '수입 PPM',
    unit: 'PPM',
    dir: 'down',
    kind: 'ratio',
    k: 1e6,
    note: '협력사 · 공동 귀책 불량수량 ÷ 입고수량 (협력사 품질과 같은 기준)',
    part: (m) => {
      let a = 0,
        b = 0;
      db.suppliers.forEach((s) => {
        const r = supMonthPpm(s.id, m);
        a += r.q;
        b += r.rcv;
      });
      return { a, b };
    },
  },
  {
    key: 'claim',
    name: '고객 클레임',
    unit: '건',
    dir: 'down',
    kind: 'sum',
    note: '발생처가 고객인 불량의 건수 (불량 발생일 기준)',
    part: (m) => ({ a: db.defects.filter((d) => isExt(d) && inM(d.date, m)).length, b: 1 }),
  },
  {
    key: 'defect',
    name: '불량 발생',
    unit: '건',
    dir: 'down',
    kind: 'sum',
    note: '모든 발생처의 불량 건수 (불량 발생일 기준)',
    part: (m) => ({ a: db.defects.filter((d) => inM(d.date, m)).length, b: 1 }),
  },
  {
    key: 'copq',
    name: '실패비용',
    unit: '원',
    dir: 'down',
    kind: 'sum',
    note: '불량 비용의 합계 (비용 발생일 기준 — COPQ 화면과 같음)',
    part: (m) => ({ a: allCostIn(m), b: 1 }),
  },
  {
    key: 'ncrDays',
    name: 'NCR 평균 종결 일수',
    unit: '일',
    dir: 'down',
    kind: 'ratio',
    k: 1,
    note: '그 달에 종결한 NCR 의 발행일부터 종결일까지의 평균 일수',
    part: (m) => {
      let a = 0,
        b = 0;
      db.ncrs.forEach((n) => {
        const c = ncrCloseDate(n);
        if (!inM(c, m) || !n.issueDate) return;
        a += Math.max(0, diffDays(n.issueDate, c));
        b++;
      });
      return { a, b };
    },
  },
  {
    key: 'ncrReply',
    name: '대책서 기한 내 회신율',
    unit: '%',
    dir: 'up',
    kind: 'ratio',
    k: 100,
    note: '그 달에 회신받은 NCR 대책서 중 회신 기한 안에 받은 비율',
    part: (m) => {
      const L = db.ncrs.filter((n) => inM(n.replyDate, m) && n.dueDate);
      return { a: L.filter((n) => n.replyDate <= n.dueDate).length, b: L.length };
    },
  },
  {
    key: 'inspPass',
    name: '정기검사 합격률',
    unit: '%',
    dir: 'up',
    kind: 'ratio',
    k: 100,
    note: '그 달에 한 정기검사 중 합격한 비율',
    part: (m) => {
      const L = inspAll().filter((r) => inM(r.date, m));
      return { a: L.filter((r) => r.result === '합격').length, b: L.length };
    },
  },
];
// 화면에 보이는 모든 KPI: 자동 다음에 직접 입력. 각 항목에 months(값 12개 · 아직 안 온 달은 null) · year(연간 값)
function kpiRows(y) {
  const cfg = kpiCfg(),
    ms = Array.from({ length: 12 }, (_, i) => `${y}-${pad(i + 1)}`),
    cur = today().slice(0, 7);
  const auto = KPI_AUTO.map((K) => {
    let A = 0,
      B = 0;
    const months = ms.map((m) => {
      if (m > cur) return null;
      const p = K.part(m);
      A += p.a;
      B += p.b;
      return K.kind === 'sum' ? p.a : p.b ? (p.a / p.b) * K.k : null;
    });
    const year = K.kind === 'sum' ? (ms[0] > cur ? null : A) : B ? (A / B) * K.k : null;
    return { ...K, auto: true, months, year };
  });
  const custom = cfg.custom.map((c) => {
    const v = cfg.vals[c.id] || {},
      months = ms.map((m) => (v[m] === '' || v[m] == null || !isFinite(Number(v[m])) ? null : Number(v[m]))),
      got = months.filter((x) => x != null);
    const year = !got.length
      ? null
      : c.agg === 'avg'
        ? got.reduce((a, x) => a + x, 0) / got.length
        : c.agg === 'last'
          ? got[got.length - 1]
          : got.reduce((a, x) => a + x, 0);
    return { key: c.id, name: c.name, unit: c.unit || '', dir: c.dir === 'up' ? 'up' : 'down', agg: c.agg || 'sum', auto: false, months, year };
  });
  return [...auto, ...custom].map((r) => {
    const t = (cfg.targets[y] || {})[r.key];
    return { ...r, target: t === '' || t == null || !isFinite(Number(t)) ? null : Number(t) };
  });
}
// 달성 여부: 목표가 없거나 값이 없으면 ''
const kpiHit = (r, v) => (r.target == null || v == null ? '' : (r.dir === 'up' ? v >= r.target : v <= r.target) ? 'ok' : 'bad');
function kpiFmt(r, v) {
  if (v == null) return '-';
  if (r.unit === '원') return won(v);
  const d = r.unit === '%' || (Math.abs(v) < 100 && v % 1) ? 1 : 0;
  return Number(v.toFixed(d)).toLocaleString('ko-KR');
}
// 연간 목표를 다달이 비교할 때: 합계로 모으는 지표는 목표 ÷ 12 를 그 달 목표로 봄
const kpiSumLike = (r) => (r.auto ? r.kind === 'sum' : r.agg === 'sum');
const kpiMonthRow = (r) => (kpiSumLike(r) && r.target != null ? { ...r, target: r.target / 12 } : r);
function kpiYears() {
  const s = new Set([today().slice(0, 4)]),
    cfg = kpiCfg();
  Object.keys(cfg.targets).forEach((y) => /^\d{4}$/.test(y) && s.add(y));
  Object.values(cfg.vals).forEach((v) => Object.keys(v || {}).forEach((m) => /^\d{4}-/.test(m) && s.add(m.slice(0, 4))));
  db.defects.forEach((d) => d.date && s.add(d.date.slice(0, 4)));
  return [...s].sort().reverse();
}
function renderKpi() {
  const y = (state.kpiYear = state.kpiYear || today().slice(0, 4)),
    rows = kpiRows(y),
    sel = rows.find((r) => r.key === state.kpiSel) || rows[0],
    withT = rows.filter((r) => r.target != null),
    hitN = withT.filter((r) => kpiHit(r, r.year) === 'ok').length;
  const ed = (k) => (RO ? '' : ` <button class="b s" onclick="event.stopPropagation();kpiEdit('${k}')">수정</button>`);
  const tile = (r) => {
    const h = kpiHit(r, r.year);
    return `<div class="kpi go ${h} ${r.key === sel.key ? 'on' : ''}" onclick="state.kpiSel='${r.key}';render()" title="${esc(r.note || '')}">
      <div class="l">${esc(r.name)}${r.auto ? '' : ' <span class="bg mut" style="font-size:10.5px">직접 입력</span>'}</div>
      <div class="v">${kpiFmt(r, r.year)}<span style="font-size:12px;font-weight:normal"> ${esc(r.unit)}</span></div>
      <div class="s">${r.target == null ? '목표 없음' : `목표 ${kpiFmt(r, r.target)} ${esc(r.unit)} · ${h === 'ok' ? '달성' : h === 'bad' ? '미달' : '-'}`}</div></div>`;
  };
  const th = Array.from({ length: 12 }, (_, i) => `<th class="n">${i + 1}월</th>`).join('');
  const tr = (r) => {
    const mr = kpiMonthRow(r);
    return `<tr${r.key === sel.key ? ' style="background:#f3f8f8"' : ''}><td><a class="lk" onclick="state.kpiSel='${r.key}';render()">${esc(r.name)}</a>${
      r.auto ? '' : ' <span class="bg mut" style="font-size:10.5px">직접 입력</span>'
    }</td><td>${esc(r.unit)}</td><td class="muted" style="font-size:12px">${KPI_DIR[r.dir]}</td>
      <td class="n">${r.target == null ? '' : kpiFmt(r, r.target)}</td>${r.months
        .map((v) => `<td class="n"><span class="${kpiHit(mr, v) === 'bad' ? 'kbad' : kpiHit(mr, v) === 'ok' ? 'kok' : ''}">${v == null ? '' : kpiFmt(r, v)}</span></td>`)
        .join('')}
      <td class="n"><b>${kpiFmt(r, r.year)}</b></td><td>${
        kpiHit(r, r.year) ? `<span class="bg ${kpiHit(r, r.year)}">${kpiHit(r, r.year) === 'ok' ? '달성' : '미달'}</span>` : ''
      }</td><td class="noprint" style="white-space:nowrap">${ed(r.key)}</td></tr>`;
  };
  return `<div class="card noprint"><div class="row"><b>연도</b><select onchange="state.kpiYear=this.value;render()">${kpiYears()
    .map((x) => `<option ${x === y ? 'selected' : ''}>${x}</option>`)
    .join('')}</select><span style="flex:1"></span>${
    RO ? '' : '<button class="b p" onclick="kpiEdit()">KPI 추가</button>'
  }<button class="b" onclick="exportKpiCSV()">엑셀</button></div>
    <div class="help" style="margin-top:6px">자동 KPI는 QIS에 넣은 불량 · NCR · 입고 · 정기검사 기록으로 계산합니다. 직접 입력 KPI는 월별 실적을 손으로 넣습니다.
      목표는 연도마다 넣습니다. 합계로 모으는 KPI(건수 · 금액)는 연간 목표의 12분의 1을 그 달의 목표로 보고 색을 표시합니다.</div></div>
  <div class="card"><h3>${y} 달성 현황 <span class="bg ${withT.length ? (hitN === withT.length ? 'ok' : 'warn') : 'mut'}">${
    withT.length ? `목표 ${withT.length}개 중 ${hitN}개 달성` : '목표 없음'
  }</span></h3><div class="kpis kpisel">${rows.map(tile).join('')}</div></div>
  <div class="card"><h3>${esc(sel.name)} — 월별 추이<span class="sp"></span>${ed(sel.key)}</h3>${
    sel.note ? `<div class="help" style="margin-bottom:6px">${esc(sel.note)}</div>` : ''
  }${kpiChart(sel)}</div>
  <div class="card"><h3>월별 실적</h3><div class="tw"><table class="kpit"><thead><tr><th>KPI</th><th>단위</th><th>방향</th><th class="n">목표</th>${th}
    <th class="n">연간</th><th>달성</th><th class="noprint"></th></tr></thead><tbody>${rows.map(tr).join('')}</tbody></table></div></div>`;
}
// 월별 막대 (목표 달성 = 초록 · 미달 = 빨강 · 목표 없음 = 기본색) + 목표 점선
function kpiChart(r) {
  const mr = kpiMonthRow(r);
  return chartBox((W) => {
    const H = 230,
      pl = 58,
      pr = 10,
      pt = 20,
      pb = 34,
      vals = r.months.map((v) => v || 0),
      max = Math.max(1e-9, ...vals, mr.target || 0) * 1.1,
      gw = (W - pl - pr) / 12,
      bw = Math.min(34, gw - 8),
      Y = (v) => pt + (H - pt - pb) * (1 - v / max);
    let g = '';
    for (let i = 0; i <= 4; i++) {
      const v = (max * i) / 4;
      g += `<line x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}" stroke="#e6ebef"/><text x="${pl - 6}" y="${Y(v) + 4}" text-anchor="end" font-size="11.5" fill="#5b6875">${fmtShort(v)}</text>`;
    }
    r.months.forEach((v, i) => {
      const cx = pl + gw * i + gw / 2,
        h = kpiHit(mr, v),
        c = h === 'ok' ? '#1a8f5a' : h === 'bad' ? '#c0392b' : '#007A78';
      if (v != null) {
        g += `<rect x="${cx - bw / 2}" y="${Y(v)}" width="${bw}" height="${Math.max(0, H - pb - Y(v))}" fill="${c}" rx="2"><title>${i + 1}월: ${kpiFmt(r, v)} ${esc(r.unit)}</title></rect>`;
        g += `<text x="${cx}" y="${Y(v) - 4}" text-anchor="middle" font-size="11" fill="#16202a">${r.unit === '원' ? fmtShort(v) : kpiFmt(r, v)}</text>`;
      }
      g += `<text x="${cx}" y="${H - pb + 14}" text-anchor="middle" font-size="11.5" fill="#5b6875">${i + 1}월</text>`;
    });
    if (mr.target != null) {
      const ty = Y(mr.target);
      g += `<line x1="${pl}" x2="${W - pr}" y1="${ty}" y2="${ty}" stroke="#d68910" stroke-width="1.5" stroke-dasharray="6 4"/>`;
      g += `<text x="${W - pr}" y="${ty - 5}" text-anchor="end" font-size="11.5" fill="#b9770e">${kpiSumLike(r) ? '월 목표' : '목표'} ${kpiFmt(r, mr.target)}</text>`;
    }
    return `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}">${g}</svg>`;
  }, 230);
}
/* ---- 추가 · 수정 ---- */
function kpiEdit(key) {
  if (RO) return;
  const cfg = kpiCfg(),
    y = state.kpiYear || today().slice(0, 4),
    A = KPI_AUTO.find((k) => k.key === key),
    C = !A && key ? cfg.custom.find((c) => c.id === key) : null;
  if (key && !A && !C) return;
  const isNew = !A && !C,
    c = C || { name: '', unit: '', dir: 'down', agg: 'sum' },
    tg = (cfg.targets[y] || {})[key] ?? '',
    v = (C && cfg.vals[C.id]) || {};
  const sel = (n, map, cur) => `<select name="${n}">${Object.entries(map)
    .map(([k, l]) => `<option value="${k}" ${k === cur ? 'selected' : ''}>${l}</option>`)
    .join('')}</select>`;
  const monthIn = Array.from({ length: 12 }, (_, i) => {
    const m = `${y}-${pad(i + 1)}`;
    return `<label>${i + 1}월<input type="number" step="any" name="m${pad(i + 1)}" value="${esc(v[m] ?? '')}"></label>`;
  }).join('');
  const body = A
    ? `<div class="help" style="margin-bottom:8px">${esc(A.note)}. QIS 기록으로 계산하므로 목표만 넣습니다.</div>
      <div class="fg"><label>${y}년 목표 (${esc(A.unit)}) <span class="muted" style="font-weight:normal">${KPI_DIR[A.dir]} · 비우면 목표 없음</span>
        <input type="number" step="any" name="target" value="${esc(tg)}"></label></div>`
    : `<div class="fg"><label>KPI 이름 *<input name="name" value="${esc(c.name)}" placeholder="예: 고객 만족도"></label>
      <label>단위<input name="unit" value="${esc(c.unit)}" placeholder="예: 점, %, 건"></label>
      <label>방향${sel('dir', KPI_DIR, c.dir)}</label><label>연간 값 계산${sel('agg', KPI_AGG, c.agg || 'sum')}</label>
      <label>${y}년 목표 <span class="muted" style="font-weight:normal">비우면 목표 없음</span><input type="number" step="any" name="target" value="${esc(tg)}"></label></div>
      <h4 style="margin:12px 0 6px">${y}년 월별 실적 <span class="muted" style="font-weight:normal;font-size:12px">비운 달은 계산에서 뺍니다</span></h4>
      <div class="fg kpim">${monthIn}</div>`;
  const btns = [
    { label: '취소', fn: closeModal },
    { label: '저장', cls: 'p', fn: () => kpiSave(key, isNew) },
  ];
  if (C) btns.unshift({ label: '삭제', cls: 'd', fn: () => kpiDel(C.id) });
  openModal(isNew ? 'KPI 추가' : `KPI 수정 — ${A ? A.name : c.name}`, body, btns);
}
function kpiSave(key, isNew) {
  const f = $('#mf').elements,
    cfg = kpiCfg(),
    y = state.kpiYear || today().slice(0, 4),
    A = KPI_AUTO.find((k) => k.key === key);
  const nv = (s) => (String(s).trim() === '' || !isFinite(Number(s)) ? '' : Number(s));
  if (!A) {
    const name = f.name.value.trim();
    if (!name) return toast('KPI 이름이 없습니다. 이름을 넣으세요.');
    let C = cfg.custom.find((c) => c.id === key);
    if (!C) {
      C = { id: 'c_' + uid() };
      cfg.custom.push(C);
    }
    Object.assign(C, { name, unit: f.unit.value.trim(), dir: f.dir.value === 'up' ? 'up' : 'down', agg: KPI_AGG[f.agg.value] ? f.agg.value : 'sum' });
    key = C.id;
    const v = (cfg.vals[key] = { ...(cfg.vals[key] || {}) });
    for (let i = 1; i <= 12; i++) {
      const m = `${y}-${pad(i)}`,
        x = nv(f['m' + pad(i)].value);
      if (x === '') delete v[m];
      else v[m] = x;
    }
  }
  const t = (cfg.targets[y] = { ...(cfg.targets[y] || {}) }),
    tv = nv(f.target.value);
  if (tv === '') delete t[key];
  else t[key] = tv;
  state.kpiSel = key;
  save();
  closeModal(true);
  render();
  toast(isNew ? 'KPI를 추가했습니다' : 'KPI를 저장했습니다');
}
async function kpiDel(id) {
  const cfg = kpiCfg(),
    C = cfg.custom.find((c) => c.id === id);
  if (!C) return;
  if (!(await askConfirm({ title: `‘${C.name}’ KPI를 삭제할까요?`, msg: '모든 연도의 목표와 월별 실적도 함께 삭제합니다.', ok: '삭제' }))) return;
  const snap = await takeSnap();
  cfg.custom = cfg.custom.filter((c) => c.id !== id);
  delete cfg.vals[id];
  Object.values(cfg.targets).forEach((t) => t && delete t[id]);
  save();
  closeModal(true);
  render();
  offerUndo(snap, 'KPI를 삭제했습니다');
}
function exportKpiCSV() {
  const y = state.kpiYear || today().slice(0, 4),
    rows = kpiRows(y),
    raw = (v) => (v == null ? '' : Math.round(v * 100) / 100);
  downloadCSV(`KPI_${y}.csv`, [
    ['KPI', '구분', '단위', '방향', '목표', ...Array.from({ length: 12 }, (_, i) => `${i + 1}월`), '연간', '달성'],
    ...rows.map((r) => [
      r.name,
      r.auto ? '자동' : '직접 입력',
      r.unit,
      KPI_DIR[r.dir],
      raw(r.target),
      ...r.months.map(raw),
      raw(r.year),
      { ok: '달성', bad: '미달' }[kpiHit(r, r.year)] || '',
    ]),
  ]);
}
