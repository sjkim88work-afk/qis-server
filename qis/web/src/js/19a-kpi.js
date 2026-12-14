/* ================= KPI 관리 =================
   · 자동 KPI: QIS 데이터로 계산 (수입 PPM · 고객 클레임 · 비용 회수율 · 8D 기한 내 종결률 …)
   · 직접 입력 KPI: 사용자가 만든 지표. 실적을 손으로 넣음 (월간이면 달마다, 분기면 분기마다)
   · KPI마다 구분(고유업무 · 전략과제) · 가중치(%) · 주기(월간 · 월간·누적 · 분기)를 정하고, 연도별 목표를 넣음
   · 종합 점수 = Σ 가중치 × 달성률 (달성률 상한 100%)
   · 저장 위치: db.settings.kpi = {
       targets: {연도: {KPI 키: 목표}},
       meta: {KPI 키: {group, weight, period: 'm'|'mc'|'q', hide}},
       custom: [{id, name, unit, dir, agg}],
       vals: {KPI 키: {'YYYY-MM' 또는 'YYYY-Qn': 값}} }
     설정 문서 하나에 들어가므로 서버 · 백업 · SQLite 내보내기의 구조를 바꾸지 않음 */
const KPI_DIR = { down: '낮을수록 좋음', up: '높을수록 좋음' };
const KPI_AGG = { sum: '합계', avg: '평균', last: '마지막 값' };
const KPI_PER = { m: '월간', mc: '월간 · 누적', q: '분기' };
const KPI_GRP = ['고유업무', '전략과제'];
function kpiCfg() {
  let k = db.settings.kpi;
  const obj = (v) => v && typeof v === 'object' && !Array.isArray(v);
  if (!obj(k)) k = db.settings.kpi = {};
  ['targets', 'meta', 'vals'].forEach((n) => {
    if (!obj(k[n])) k[n] = {};
  });
  if (!Array.isArray(k.custom)) k.custom = [];
  return k;
}
const kpiMeta = (key) => {
  const m = kpiCfg().meta[key] || {};
  return { group: KPI_GRP.includes(m.group) ? m.group : '', weight: num(m.weight), period: KPI_PER[m.period] ? m.period : 'm', hide: !!m.hide };
};
const inM = (s, m) => (s || '').startsWith(m);
const supResp = (d) => d.resp === '협력사' || d.resp === '공동'; // 협력사 귀책 (공동 포함 · 귀책 미정은 뺌)
/* 자동 KPI: part(m) 는 그 달의 {a, b}. 값 = kind 'sum' 이면 a, 'ratio' 이면 a ÷ b × k (b 가 0 이면 값 없음).
   분기 · 누적 · 연간 값도 같은 식 — 그 기간의 a · b 를 더해서 계산 (달별 비율의 평균이 아님) */
const KPI_AUTO = [
  {
    key: 'ppm',
    name: '협력사 입고불량 PPM',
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
    key: 'supClaim',
    name: '협력사 귀책 고객 클레임',
    unit: '건',
    dir: 'down',
    kind: 'sum',
    note: '발생처가 고객이고 귀책이 협력사 · 공동인 불량의 건수 (불량 발생일 기준 · 귀책 미정은 뺌)',
    part: (m) => ({ a: db.defects.filter((d) => isExt(d) && supResp(d) && inM(d.date, m)).length, b: 1 }),
  },
  {
    key: 'recovery',
    name: '협력사 귀책 비용 회수율',
    unit: '%',
    dir: 'up',
    kind: 'ratio',
    k: 100,
    note: '그 기간에 발생한 협력사 · 공동 귀책 불량의 회수액 ÷ 협력사 몫 비용 (공동 귀책은 분담 비율만큼). 불량 발생일 기준',
    part: (m) => {
      let a = 0,
        b = 0;
      db.defects.forEach((d) => {
        if (!supResp(d) || !inM(d.date, m)) return;
        a += recvOf(d);
        b += costTotal(d) * shareOf(d);
      });
      return { a, b };
    },
  },
  {
    key: 'ncr8d',
    name: '8D 기한 내 종결률',
    unit: '%',
    dir: 'up',
    kind: 'ratio',
    k: 100,
    note: '검증 기한이 그 기간에 든 NCR 중 기한 안에 종결한 비율 (오늘 이후의 기한은 뺌 · 단순 통보는 뺌)',
    part: (m) => {
      const t = today(),
        L = db.ncrs.filter((n) => n.reqType !== '단순 통보' && inM(n.verifyDue, m) && n.verifyDue <= t);
      return {
        a: L.filter((n) => {
          const c = ncrCloseDate(n);
          return c && c <= n.verifyDue;
        }).length,
        b: L.length,
      };
    },
  },
  {
    key: 'claim',
    name: '고객 클레임 (전체)',
    unit: '건',
    dir: 'down',
    kind: 'sum',
    note: '발생처가 고객인 모든 불량의 건수 (불량 발생일 기준)',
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
    note: '그 기간에 종결한 NCR 의 발행일부터 종결일까지의 평균 일수',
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
    note: '그 기간에 회신받은 NCR 대책서 중 회신 기한 안에 받은 비율',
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
    note: '그 기간에 한 정기검사 중 합격한 비율',
    part: (m) => {
      const L = inspAll().filter((r) => inM(r.date, m));
      return { a: L.filter((r) => r.result === '합격').length, b: L.length };
    },
  },
];
const kpiNum = (v) => (v === '' || v == null || !isFinite(Number(v)) ? null : Number(v));
const qOf = (i) => Math.floor(i / 3); // 달 순번(0~11) → 분기 순번(0~3)
// 직접 입력 값 모으기 (합계 · 평균 · 마지막 값)
function kpiAggr(xs, agg) {
  const g = xs.filter((x) => x != null);
  if (!g.length) return null;
  if (agg === 'avg') return g.reduce((a, x) => a + x, 0) / g.length;
  if (agg === 'last') return g[g.length - 1];
  return g.reduce((a, x) => a + x, 0);
}
/* KPI 한 줄: months(12) · cum(12, 1월부터 그 달까지) · quarters(4) · year. 아직 안 온 달 · 분기는 null */
function kpiRow(src, y) {
  const cfg = kpiCfg(),
    cur = today().slice(0, 7),
    ms = Array.from({ length: 12 }, (_, i) => `${y}-${pad(i + 1)}`),
    r = { ...src, ...kpiMeta(src.key) };
  if (src.auto) {
    const p = ms.map((m) => (m > cur ? null : src.part(m))),
      val = (A, B) => (src.kind === 'sum' ? A : B ? (A / B) * src.k : null),
      over = (L) => {
        const g = L.filter(Boolean);
        return g.length ? val(g.reduce((a, x) => a + x.a, 0), g.reduce((a, x) => a + x.b, 0)) : null;
      };
    r.months = p.map((x) => (x ? val(x.a, x.b) : null));
    r.cum = p.map((x, i) => (x ? over(p.slice(0, i + 1)) : null));
    r.quarters = [0, 1, 2, 3].map((q) => over(p.slice(q * 3, q * 3 + 3)));
    r.year = over(p);
  } else {
    const v = cfg.vals[src.key] || {};
    if (r.period === 'q') {
      r.quarters = [1, 2, 3, 4].map((q) => kpiNum(v[`${y}-Q${q}`]));
      r.months = Array(12).fill(null);
      r.cum = Array(12).fill(null);
    } else {
      r.months = ms.map((m) => kpiNum(v[m]));
      r.cum = r.months.map((x, i) => (x == null ? null : kpiAggr(r.months.slice(0, i + 1), src.agg)));
      r.quarters = [0, 1, 2, 3].map((q) => kpiAggr(r.months.slice(q * 3, q * 3 + 3), src.agg));
    }
    r.year = kpiAggr(r.period === 'q' ? r.quarters : r.months, src.agg);
  }
  r.target = kpiNum((cfg.targets[y] || {})[src.key]);
  return r;
}
function kpiRows(y) {
  const C = kpiCfg().custom.map((c) => ({
    key: c.id,
    name: c.name,
    unit: c.unit || '',
    dir: c.dir === 'up' ? 'up' : 'down',
    agg: KPI_AGG[c.agg] ? c.agg : 'sum',
    auto: false,
  }));
  const rows = [...KPI_AUTO.map((K) => ({ ...K, auto: true })), ...C].map((s) => kpiRow(s, y));
  const go = (r) => (r.group ? KPI_GRP.indexOf(r.group) : 9);
  return rows.map((r, i) => ({ r, i })).sort((a, b) => go(a.r) - go(b.r) || a.i - b.i).map((x) => x.r);
}
// 합계로 모으는 KPI(건수 · 금액 · 직접 입력 합계)는 연간 목표를 기간 길이만큼 나눠 그 기간의 목표로 봄
const kpiSumLike = (r) => (r.auto ? r.kind === 'sum' : r.agg === 'sum');
const kpiTgt = (r, part) => (r.target == null ? null : kpiSumLike(r) ? r.target * part : r.target);
const kpiHitV = (r, v, t) => (t == null || v == null ? '' : (r.dir === 'up' ? v >= t : v <= t) ? 'ok' : 'bad');
const kpiHit = (r, v) => kpiHitV(r, v, r.target);
// 연간 달성률(0~1, 상한 1). 낮을수록 좋은 KPI는 목표 ÷ 실적
function kpiRate(r) {
  const v = r.year,
    t = r.target;
  if (v == null || t == null) return null;
  if (r.dir === 'up') return t <= 0 ? 1 : Math.max(0, Math.min(1, v / t));
  if (v <= t) return 1;
  return v <= 0 ? 1 : Math.max(0, Math.min(1, t / v));
}
function kpiFmt(r, v) {
  if (v == null) return '-';
  if (r.unit === '원') return won(v);
  const d = r.unit === '%' || (Math.abs(v) < 100 && v % 1) ? 1 : 0;
  return Number(v.toFixed(d)).toLocaleString('ko-KR');
}
const pct = (x) => (x == null ? '-' : Math.round(x * 1000) / 10 + '%');
function kpiYears() {
  const s = new Set([today().slice(0, 4)]),
    cfg = kpiCfg();
  Object.keys(cfg.targets).forEach((y) => /^\d{4}$/.test(y) && s.add(y));
  Object.values(cfg.vals).forEach((v) => Object.keys(v || {}).forEach((m) => /^\d{4}-/.test(m) && s.add(m.slice(0, 4))));
  db.defects.forEach((d) => d.date && s.add(d.date.slice(0, 4)));
  return [...s].sort().reverse();
}
// 종합 점수: 가중치가 있는 KPI만. 목표 · 실적이 없는 KPI는 점수 0 으로 셈 (빠진 것을 숨기지 않게)
function kpiScore(rows) {
  const W = rows.filter((r) => r.weight > 0),
    wsum = W.reduce((a, r) => a + r.weight, 0),
    pts = W.reduce((a, r) => a + r.weight * (kpiRate(r) || 0), 0),
    miss = W.filter((r) => kpiRate(r) == null);
  return { W, wsum, pts, miss };
}
function renderKpi() {
  const y = (state.kpiYear = state.kpiYear || today().slice(0, 4)),
    all = kpiRows(y),
    rows = all.filter((r) => !r.hide),
    hid = all.filter((r) => r.hide),
    sel = rows.find((r) => r.key === state.kpiSel) || rows[0],
    S = kpiScore(rows);
  const ed = (k) => (RO ? '' : ` <button class="b s" onclick="event.stopPropagation();kpiEdit('${k}')">수정</button>`);
  const tag = (r) => (r.auto ? '' : ' <span class="bg mut" style="font-size:10.5px">직접 입력</span>');
  const tile = (r) => {
    const h = kpiHit(r, r.year);
    return `<div class="kpi go ${h} ${sel && r.key === sel.key ? 'on' : ''}" onclick="state.kpiSel='${r.key}';render()" title="${esc(r.note || '')}">
      <div class="l">${esc(r.name)}${r.weight ? ` <span class="muted">${r.weight}%</span>` : ''}</div>
      <div class="v">${kpiFmt(r, r.year)}<span style="font-size:12px;font-weight:normal"> ${esc(r.unit)}</span></div>
      <div class="s">${r.target == null ? '목표 없음' : `목표 ${kpiFmt(r, r.target)} ${esc(r.unit)} · 달성률 ${pct(kpiRate(r))}`}</div></div>`;
  };
  const scoreTile = S.W.length
    ? `<div class="kpi ${S.miss.length ? 'warn' : S.pts >= S.wsum ? 'ok' : ''}" title="Σ 가중치 × 달성률 (달성률 상한 100%)">
      <div class="l">종합 점수</div><div class="v">${Math.round(S.pts * 10) / 10}<span style="font-size:12px;font-weight:normal"> / ${S.wsum}</span></div>
      <div class="s">${S.wsum !== 100 ? `<span style="color:var(--bad)">가중치 합 ${S.wsum}%</span>` : '가중치 합 100%'}${
        S.miss.length ? ` · 목표 · 실적 없음 ${S.miss.length}개 (0점)` : ''
      }</div></div>`
    : '';
  return `<div class="card noprint"><div class="row"><b>연도</b><select onchange="state.kpiYear=this.value;render()">${kpiYears()
    .map((x) => `<option ${x === y ? 'selected' : ''}>${x}</option>`)
    .join('')}</select><span style="flex:1"></span>${
    RO
      ? ''
      : `${S.W.length ? '' : '<button class="b" onclick="kpiPreset()">설정표 예시 넣기</button>'}<button class="b p" onclick="kpiEdit()">KPI 추가</button>`
  }<button class="b" onclick="exportKpiCSV()">엑셀</button></div>
    <div class="help" style="margin-top:6px">자동 KPI는 QIS에 넣은 불량 · NCR · 입고 · 정기검사 기록으로 계산합니다. 직접 입력 KPI는 실적을 손으로 넣습니다.
      KPI마다 "수정"에서 구분 · 가중치 · 주기 · 그 연도의 목표를 정하세요. 건수 · 금액처럼 합계로 모으는 KPI는 연간 목표를 달(12분의 1) · 분기(4분의 1)로 나눠 비교합니다.${
        hid.length && !RO
          ? `<br>숨긴 자동 KPI: ${hid.map((r) => `<a class="lk" onclick="kpiEdit('${r.key}')">${esc(r.name)}</a>`).join(' · ')}`
          : ''
      }</div></div>
  <div class="card"><h3>${y} 달성 현황</h3><div class="kpis kpisel">${scoreTile}${rows.map(tile).join('')}</div></div>
  ${
    sel
      ? `<div class="card"><h3>${esc(sel.name)} — ${KPI_PER[sel.period]} 추이<span class="sp"></span>${ed(sel.key)}</h3>${
          sel.note ? `<div class="help" style="margin-bottom:6px">${esc(sel.note)}</div>` : ''
        }${kpiChart(sel)}</div>`
      : ''
  }
  <div class="card"><h3>KPI 실적</h3><div class="tw">${kpiTable(rows, ed, tag)}</div></div>`;
}
function kpiTable(rows, ed, tag) {
  const th = Array.from({ length: 12 }, (_, i) => `<th class="n">${i + 1}월</th>`).join('');
  const cell = (r, v, t, extra = '') =>
    `<td class="n"${extra}><span class="${{ ok: 'kok', bad: 'kbad' }[kpiHitV(r, v, t)] || ''}">${v == null ? '' : kpiFmt(r, v)}</span>`;
  const body = (r) => {
    if (r.period === 'q') return r.quarters.map((v) => cell(r, v, kpiTgt(r, 1 / 4), ' colspan="3"') + '</td>').join('');
    return r.months
      .map((v, i) => {
        const c = r.cum[i];
        return (
          cell(r, v, kpiTgt(r, 1 / 12)) +
          (r.period === 'mc' && c != null
            ? `<div class="kcum ${{ ok: 'kok', bad: 'kbad' }[kpiHitV(r, c, kpiTgt(r, (i + 1) / 12))] || ''}">누계 ${kpiFmt(r, c)}</div>`
            : '') +
          '</td>'
        );
      })
      .join('');
  };
  const sel = state.kpiSel;
  const grpN = {};
  rows.forEach((r) => (grpN[r.group] = (grpN[r.group] || 0) + 1));
  let last = null;
  const tr = (r) => {
    const g = r.group !== last ? `<td rowspan="${grpN[r.group]}" class="kgrp">${esc(r.group || '-')}</td>` : '';
    last = r.group;
    const rt = kpiRate(r);
    return `<tr${r.key === sel ? ' class="ksel"' : ''}>${g}<td><a class="lk" onclick="state.kpiSel='${r.key}';render()" title="${esc(
      KPI_DIR[r.dir] + (r.note ? ' · ' + r.note : ''),
    )}">${esc(r.name)}</a>${tag(r)}</td><td class="n">${r.weight ? r.weight + '%' : ''}</td><td>${KPI_PER[r.period]}</td><td>${esc(r.unit)}</td>
      <td class="n">${r.target == null ? '' : kpiFmt(r, r.target)}</td>${body(r)}
      <td class="n"><b>${kpiFmt(r, r.year)}</b></td><td class="n">${rt == null ? '' : `<span class="bg ${rt >= 1 ? 'ok' : 'bad'}">${pct(rt)}</span>`}</td>
      <td class="n">${r.weight && rt != null ? Math.round(r.weight * rt * 10) / 10 : ''}</td><td class="noprint" style="white-space:nowrap">${ed(r.key)}</td></tr>`;
  };
  return `<table class="kpit"><thead><tr><th>구분</th><th>KPI</th><th class="n">가중치</th><th>주기</th><th>단위</th><th class="n">연간 목표</th>${th}
    <th class="n">연간</th><th class="n">달성률</th><th class="n">점수</th><th class="noprint"></th></tr></thead><tbody>${rows.map(tr).join('')}</tbody></table>`;
}
// 막대 (기간 목표 달성 = 초록 · 미달 = 빨강 · 목표 없음 = 기본색) + 목표 점선 + (월간·누적이면) 누계 선
function kpiChart(r) {
  const q = r.period === 'q',
    labels = q ? ['1분기', '2분기', '3분기', '4분기'] : Array.from({ length: 12 }, (_, i) => `${i + 1}월`),
    vals = q ? r.quarters : r.months,
    tg = kpiTgt(r, q ? 1 / 4 : 1 / 12),
    cum = r.period === 'mc' ? r.cum : null;
  return chartBox((W) => {
    const H = 230,
      pl = 58,
      pr = 10,
      pt = 20,
      pb = 34,
      n = labels.length,
      max = Math.max(1e-9, ...vals.map((v) => v || 0), ...(cum || []).map((v) => v || 0), tg || 0) * 1.1,
      gw = (W - pl - pr) / n,
      bw = Math.min(q ? 60 : 34, gw - 8),
      Y = (v) => pt + (H - pt - pb) * (1 - v / max),
      lab = (v) => (r.unit === '원' ? fmtShort(v) : kpiFmt(r, v));
    let g = '';
    for (let i = 0; i <= 4; i++) {
      const v = (max * i) / 4;
      g += `<line x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}" stroke="#e6ebef"/><text x="${pl - 6}" y="${Y(v) + 4}" text-anchor="end" font-size="11.5" fill="#5b6875">${fmtShort(v)}</text>`;
    }
    vals.forEach((v, i) => {
      const cx = pl + gw * i + gw / 2,
        h = kpiHitV(r, v, tg),
        c = h === 'ok' ? '#1a8f5a' : h === 'bad' ? '#c0392b' : '#007A78';
      if (v != null) {
        g += `<rect x="${cx - bw / 2}" y="${Y(v)}" width="${bw}" height="${Math.max(0, H - pb - Y(v))}" fill="${c}" rx="2"><title>${labels[i]}: ${kpiFmt(r, v)} ${esc(r.unit)}</title></rect>`;
        g += `<text x="${cx}" y="${Y(v) - 4}" text-anchor="middle" font-size="11" fill="#16202a">${lab(v)}</text>`;
      }
      g += `<text x="${cx}" y="${H - pb + 14}" text-anchor="middle" font-size="11.5" fill="#5b6875">${labels[i]}</text>`;
    });
    if (cum && kpiSumLike(r) === false) {
      const pts = cum.map((v, i) => (v == null ? null : `${pl + gw * i + gw / 2},${Y(v)}`)).filter(Boolean);
      if (pts.length) {
        g += `<polyline points="${pts.join(' ')}" fill="none" stroke="#34495e" stroke-width="2"/>`;
        g += pts.map((p) => `<circle cx="${p.split(',')[0]}" cy="${p.split(',')[1]}" r="3" fill="#34495e"/>`).join('');
        g += `<text x="${pl + 4}" y="${pt - 6}" font-size="11.5" fill="#34495e">— 누계</text>`;
      }
    }
    if (tg != null) {
      const ty = Y(tg);
      g += `<line x1="${pl}" x2="${W - pr}" y1="${ty}" y2="${ty}" stroke="#d68910" stroke-width="1.5" stroke-dasharray="6 4"/>`;
      g += `<text x="${W - pr}" y="${ty - 5}" text-anchor="end" font-size="11.5" fill="#b9770e">${
        kpiSumLike(r) ? (q ? '분기 목표' : '월 목표') : '목표'
      } ${kpiFmt(r, tg)}</text>`;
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
    M = key ? kpiMeta(key) : { group: '', weight: 0, period: 'm', hide: false },
    tg = (cfg.targets[y] || {})[key] ?? '',
    v = (C && cfg.vals[C.id]) || {};
  const sel = (n, map, cur, on = '') =>
    `<select name="${n}"${on}>${Object.entries(map)
      .map(([k, l]) => `<option value="${k}" ${k === cur ? 'selected' : ''}>${l}</option>`)
      .join('')}</select>`;
  const monthIn = Array.from({ length: 12 }, (_, i) => {
    const m = `${y}-${pad(i + 1)}`;
    return `<label>${i + 1}월<input type="number" step="any" name="m${pad(i + 1)}" value="${esc(v[m] ?? '')}"></label>`;
  }).join('');
  const qIn = [1, 2, 3, 4].map((q) => `<label>${q}분기<input type="number" step="any" name="q${q}" value="${esc(v[`${y}-Q${q}`] ?? '')}"></label>`).join('');
  const common = `<label>구분${sel('group', { '': '(없음)', 고유업무: '고유업무', 전략과제: '전략과제' }, M.group)}</label>
      <label>가중치 (%) <span class="muted" style="font-weight:normal">종합 점수에 씀 · 비우면 0</span><input type="number" min="0" max="100" step="any" name="weight" value="${M.weight || ''}"></label>
      <label>주기${sel('period', KPI_PER, M.period, ' onchange="kpiPerSw(this)"')}</label>
      <label>${y}년 목표${A ? ` (${esc(A.unit)})` : ''} <span class="muted" style="font-weight:normal">${A ? KPI_DIR[A.dir] + ' · ' : ''}비우면 목표 없음</span>
        <input type="number" step="any" name="target" value="${esc(tg)}"></label>`;
  const body = A
    ? `<div class="help" style="margin-bottom:8px">${esc(A.note)}. QIS 기록으로 계산하므로 실적은 넣지 않습니다.</div>
      <div class="fg">${common}<label class="full"><span><input type="checkbox" name="hide" ${M.hide ? 'checked' : ''}> 이 KPI를 화면에서 숨기기</span></label></div>`
    : `<div class="fg"><label>KPI 이름 *<input name="name" value="${esc(c.name)}" placeholder="예: 협력사 방문 진단 / Level up"></label>
      <label>단위<input name="unit" value="${esc(c.unit)}" placeholder="예: 건, %, 점"></label>
      <label>방향${sel('dir', KPI_DIR, c.dir)}</label><label>연간 값 계산${sel('agg', KPI_AGG, c.agg || 'sum')}</label>${common}</div>
      <h4 style="margin:12px 0 6px">${y}년 실적 <span class="muted" style="font-weight:normal;font-size:12px">비운 칸은 계산에서 뺍니다</span></h4>
      <div class="fg kpim" id="kpiM" ${M.period === 'q' ? 'style="display:none"' : ''}>${monthIn}</div>
      <div class="fg kpiq" id="kpiQ" ${M.period === 'q' ? '' : 'style="display:none"'}>${qIn}</div>`;
  const btns = [
    { label: '취소', fn: closeModal },
    { label: '저장', cls: 'p', fn: () => kpiSave(key, isNew) },
  ];
  if (C) btns.unshift({ label: '삭제', cls: 'd', fn: () => kpiDel(C.id) });
  openModal(isNew ? 'KPI 추가' : `KPI 수정 — ${A ? A.name : c.name}`, body, btns);
}
// 직접 입력 KPI 창: 주기가 분기면 분기 칸, 아니면 월 칸을 보여 줌
function kpiPerSw(s) {
  const q = s.value === 'q';
  if ($('#kpiM')) $('#kpiM').style.display = q ? 'none' : '';
  if ($('#kpiQ')) $('#kpiQ').style.display = q ? '' : 'none';
}
function kpiSave(key, isNew) {
  const f = $('#mf').elements,
    cfg = kpiCfg(),
    y = state.kpiYear || today().slice(0, 4),
    A = KPI_AUTO.find((k) => k.key === key);
  const nv = (s) => (String(s).trim() === '' || !isFinite(Number(s)) ? '' : Number(s));
  const period = KPI_PER[f.period.value] ? f.period.value : 'm';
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
    const v = (cfg.vals[key] = { ...(cfg.vals[key] || {}) }),
      put = (k, x) => (x === '' ? delete v[k] : (v[k] = x));
    // 보이는 칸만 저장 (주기를 바꿔도 다른 주기의 값은 남겨 둠 — 다시 바꾸면 그대로 보임)
    if (period === 'q') for (let q = 1; q <= 4; q++) put(`${y}-Q${q}`, nv(f['q' + q].value));
    else for (let i = 1; i <= 12; i++) put(`${y}-${pad(i)}`, nv(f['m' + pad(i)].value));
  }
  const w = nv(f.weight.value);
  cfg.meta[key] = {
    group: KPI_GRP.includes(f.group.value) ? f.group.value : '',
    weight: w === '' ? 0 : Math.max(0, Math.min(100, w)),
    period,
    hide: !!(A && f.hide && f.hide.checked),
  };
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
  if (!(await askConfirm({ title: `‘${C.name}’ KPI를 삭제할까요?`, msg: '모든 연도의 목표와 실적도 함께 삭제합니다.', ok: '삭제' }))) return;
  const snap = await takeSnap();
  cfg.custom = cfg.custom.filter((c) => c.id !== id);
  delete cfg.vals[id];
  delete cfg.meta[id];
  Object.values(cfg.targets).forEach((t) => t && delete t[id]);
  save();
  closeModal(true);
  render();
  offerUndo(snap, 'KPI를 삭제했습니다');
}
/* 품질 KPI 설정표 예시: 고유업무 4개(자동) + 전략과제 2개(직접 입력 · 분기). 나머지 자동 KPI는 숨김. 목표는 비워 둠 */
async function kpiPreset() {
  if (RO) return;
  const ok = await askConfirm({
    title: 'KPI 설정표 예시를 넣을까요?',
    msg: '고유업무 4개(입고불량 PPM 25% · 협력사 귀책 고객 클레임 20% · 비용 회수율 15% · 8D 기한 내 종결률 20%)와 전략과제 2개(각 10%)의 구분 · 가중치 · 주기를 넣습니다. 다른 자동 KPI는 숨깁니다. 목표는 직접 넣으세요.',
    ok: '넣기',
  });
  if (!ok) return;
  const snap = await takeSnap(),
    cfg = kpiCfg(),
    set = (k, group, weight, period) => (cfg.meta[k] = { group, weight, period, hide: false });
  KPI_AUTO.forEach((K) => (cfg.meta[K.key] = { ...kpiMeta(K.key), hide: true }));
  set('ppm', '고유업무', 25, 'mc');
  set('supClaim', '고유업무', 20, 'q');
  set('recovery', '고유업무', 15, 'm');
  set('ncr8d', '고유업무', 20, 'm');
  [
    ['협력사 방문 진단 / Level up', '건'],
    ['유효성 평가 / 유지관리 점검', '건'],
  ].forEach(([name, unit]) => {
    let C = cfg.custom.find((c) => c.name === name);
    if (!C) cfg.custom.push((C = { id: 'c_' + uid(), name, unit, dir: 'up', agg: 'sum' }));
    set(C.id, '전략과제', 10, 'q');
  });
  save();
  render();
  offerUndo(snap, 'KPI 설정표 예시를 넣었습니다');
}
function exportKpiCSV() {
  const y = state.kpiYear || today().slice(0, 4),
    rows = kpiRows(y).filter((r) => !r.hide),
    raw = (v) => (v == null ? '' : Math.round(v * 100) / 100);
  downloadCSV(`KPI_${y}.csv`, [
    [
      '구분',
      'KPI',
      '계산',
      '단위',
      '방향',
      '주기',
      '가중치(%)',
      '연간 목표',
      ...Array.from({ length: 12 }, (_, i) => `${i + 1}월`),
      ...Array.from({ length: 12 }, (_, i) => `${i + 1}월 누계`),
      '1분기',
      '2분기',
      '3분기',
      '4분기',
      '연간',
      '달성률(%)',
      '점수',
    ],
    ...rows.map((r) => {
      const rt = kpiRate(r);
      return [
        r.group,
        r.name,
        r.auto ? '자동' : '직접 입력',
        r.unit,
        KPI_DIR[r.dir],
        KPI_PER[r.period],
        r.weight || '',
        raw(r.target),
        ...r.months.map(raw),
        ...r.cum.map(raw),
        ...r.quarters.map(raw),
        raw(r.year),
        rt == null ? '' : raw(rt * 100),
        r.weight && rt != null ? raw(r.weight * rt) : '',
      ];
    }),
  ]);
}
