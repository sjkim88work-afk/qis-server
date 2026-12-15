#!/usr/bin/env node
/*
 * QIS 로컬 MCP 서버 — Claude 데스크톱 앱이 QIS 조회 API(/api/v1)를 읽는 통로.
 *
 *  · 외부 패키지 없음. Claude 데스크톱 앱에 들어 있는 Node 로 돈다 (확장 파일 QIS.mcpb).
 *  · 읽기만 한다. QIS 의 /api/v1 (GET) 만 부른다. 저장은 QIS 화면으로만.
 *  · QIS 주소: 환경변수 QIS_URL (기본 http://127.0.0.1:8080). QIS 프로그램이 켜져 있어야 한다.
 *  · 전송: stdio, 줄 단위 JSON-RPC 2.0 (MCP). 시작 확인은 stderr 의 "[qis-mcp] … 시작" 한 줄.
 *  · 설명: docs/MCP_연동.md · 시험: tests/test_mcp.py
 */
'use strict';

const http = require('http');
const readline = require('readline');

const VERSION = '1.0.1';
const PROTOCOLS = ['2025-06-18', '2025-11-25', '2025-03-26', '2024-11-05'];
const BASE = (process.env.QIS_URL || 'http://127.0.0.1:8080').replace(/\/+$/, '');
const TIMEOUT_MS = Number(process.env.QIS_TIMEOUT_MS || 15000);

// ---------- QIS 조회 ----------

class QisError extends Error {
  constructor(code, message) { super(message); this.code = code; }
}

function get(path, params) {
  const u = new URL(BASE + '/api/v1' + path);
  for (const [k, v] of Object.entries(params || {})) {
    if (v !== undefined && v !== null && v !== '') u.searchParams.set(k, String(v));
  }
  if (u.protocol !== 'http:' || !['127.0.0.1', 'localhost', '[::1]'].includes(u.hostname)) {
    return Promise.reject(new QisError('bad_url', 'QIS_URL 은 이 PC 주소(127.0.0.1)만 쓸 수 있습니다'));
  }
  return new Promise((resolve, reject) => {
    const req = http.get(u, { timeout: TIMEOUT_MS, headers: { Accept: 'application/json' } }, (res) => {
      const chunks = [];
      res.on('data', (c) => chunks.push(c));
      res.on('end', () => {
        const text = Buffer.concat(chunks).toString('utf8');
        let body;
        try { body = JSON.parse(text); } catch { body = null; }
        if (res.statusCode >= 200 && res.statusCode < 300 && body) return resolve(body);
        const msg = (body && body.message) || `QIS 응답 오류 (${res.statusCode})`;
        reject(new QisError(res.statusCode === 404 ? 'not_found' : 'qis_error', msg));
      });
    });
    req.on('timeout', () => req.destroy(new QisError('timeout', 'QIS 응답이 너무 늦습니다')));
    req.on('error', (e) => {
      if (e instanceof QisError) return reject(e);
      reject(new QisError('qis_offline', `QIS에 연결할 수 없습니다 (${BASE}). QIS 프로그램을 켜 주세요.`));
    });
  });
}

/** 목록을 끝까지 받는다 (limit 1000 씩, 최대 20000 건). */
async function getAll(path, params) {
  const out = [];
  let offset = 0;
  for (;;) {
    const r = await get(path, { ...params, limit: 1000, offset });
    out.push(...(r.items || []));
    offset += 1000;
    if (offset >= (r.total || 0) || offset >= 20000 || !(r.items || []).length) break;
  }
  return out;
}

// ---------- 날짜 ----------

const pad = (n) => String(n).padStart(2, '0');
const ymd = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
function parseYmd(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(s || ''));
  if (!m) return null;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return ymd(d) === s ? d : null;
}
const addDays = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
function monday(d) { const w = (d.getDay() + 6) % 7; return addDays(d, -w); }
const ym = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}`;
const addMonths = (d, n) => new Date(d.getFullYear(), d.getMonth() + n, 1);

// ---------- 집계 ----------

function groupSum(rows, keyFn) {
  const m = new Map();
  for (const r of rows) {
    const k = keyFn(r) || '(없음)';
    const g = m.get(k) || { key: k, count: 0, qty: 0 };
    g.count += 1; g.qty += Number(r.qty) || 0;
    m.set(k, g);
  }
  return [...m.values()].sort((a, b) => b.count - a.count || b.qty - a.qty);
}

/** NCR 진행 단계 — 화면의 NCR 흐름과 같은 순서: 대책서 → 대책 검토 → 유효성 검증 → 종결 */
function ncrStage(n, today) {
  const t = ymd(today);
  if (n.verify_result === '유효') return { stage: '종결', overdue: false };
  if (!n.reply_date) return { stage: '대책서 대기', overdue: !!n.due_date && n.due_date < t, due: n.due_date || null };
  if (!n.validity) return { stage: '대책 검토', overdue: false, due: null };
  return { stage: '유효성 검증', overdue: !!n.verify_due && n.verify_due < t, due: n.verify_due || null };
}

const ncrBrief = (n, today) => ({
  id: n.id, no: n.no, title: n.title, supplier: n.supplier_name, part_no: n.part_no, part_name: n.part_name,
  issue_date: n.issue_date, reply_date: n.reply_date, validity: n.validity, verify_result: n.verify_result,
  verify_date: n.verify_date, owner: n.owner, ...ncrStage(n, today),
});

async function weeklySummary(args) {
  const today = new Date();
  let ws = args.week_start ? parseYmd(args.week_start) : monday(today);
  if (!ws) throw new QisError('invalid', 'week_start 는 YYYY-MM-DD 형식이어야 합니다');
  ws = monday(ws);
  const we = addDays(ws, 6);
  const t4 = addDays(ws, -21);                    // 4주 추이 시작
  const weeks = Math.min(Math.max(Number(args.trend_weeks) || 4, 1), 12);
  const tStart = addDays(ws, -7 * (weeks - 1));

  const [defects, ncrsAll, ppmRows] = await Promise.all([
    getAll('/defects', { from: ymd(tStart < t4 ? tStart : t4), to: ymd(we) }),
    getAll('/ncrs', {}),
    getAll('/suppliers/ppm', { from: ym(addMonths(ws, -2)), to: ym(we) }),
  ]);

  const inRange = (d, a, b) => !!d && d >= ymd(a) && d <= ymd(b);
  const thisWeek = defects.filter((d) => inRange(d.date, ws, we));
  const prevWeek = defects.filter((d) => inRange(d.date, addDays(ws, -7), addDays(ws, -1)));

  const trend = [];
  for (let i = weeks - 1; i >= 0; i--) {
    const a = addDays(ws, -7 * i), b = addDays(a, 6);
    const rows = defects.filter((d) => inRange(d.date, a, b));
    trend.push({ week_start: ymd(a), count: rows.length, qty: rows.reduce((s, r) => s + (Number(r.qty) || 0), 0) });
  }

  // PPM: 월별 전체 + 이번 달 협력사별
  const months = [...new Set(ppmRows.map((r) => r.month))].sort();
  const ppmMonths = months.map((m) => {
    const rows = ppmRows.filter((r) => r.month === m);
    const rq = rows.reduce((s, r) => s + (Number(r.receipt_qty) || 0), 0);
    const dq = rows.reduce((s, r) => s + (Number(r.ppm_defect_qty) || 0), 0);
    return { month: m, receipt_qty: rq, ppm_defect_qty: dq, defect_count: rows.reduce((s, r) => s + (Number(r.defect_count) || 0), 0),
             ppm: rq > 0 ? Math.round((dq * 1e6) / rq) : null };
  });
  const curMonth = ym(we);
  const ppmSuppliers = ppmRows.filter((r) => r.month === curMonth)
    .map((r) => ({ supplier: r.supplier_name, code: r.supplier_code, receipt_qty: Number(r.receipt_qty) || 0,
                   defect_count: Number(r.defect_count) || 0, ppm_defect_qty: Number(r.ppm_defect_qty) || 0,
                   ppm: r.ppm == null ? null : Math.round(Number(r.ppm)) }))
    .sort((a, b) => (b.ppm ?? -1) - (a.ppm ?? -1) || b.defect_count - a.defect_count);

  // NCR
  const open = ncrsAll.filter((n) => n.verify_result !== '유효').map((n) => ncrBrief(n, today));
  const order = { '대책서 대기': 0, '대책 검토': 1, '유효성 검증': 2 };
  open.sort((a, b) => (b.overdue - a.overdue) || (order[a.stage] - order[b.stage]) || String(a.issue_date || '').localeCompare(String(b.issue_date || '')));
  const issued = ncrsAll.filter((n) => inRange(n.issue_date, ws, we)).map((n) => ncrBrief(n, today));
  const closed = ncrsAll.filter((n) => n.verify_result === '유효' && inRange(n.verify_date, ws, we)).map((n) => ncrBrief(n, today));
  const stages = {};
  for (const n of open) stages[n.stage] = (stages[n.stage] || 0) + 1;

  return {
    qis_url: BASE,
    generated_at: new Date().toISOString(),
    week: { start: ymd(ws), end: ymd(we), month: curMonth },
    defects: {
      count: thisWeek.length,
      qty: thisWeek.reduce((s, r) => s + (Number(r.qty) || 0), 0),
      prev_count: prevWeek.length,
      prev_qty: prevWeek.reduce((s, r) => s + (Number(r.qty) || 0), 0),
      by_supplier: groupSum(thisWeek, (r) => r.supplier_name).slice(0, 10),
      by_type: groupSum(thisWeek, (r) => r.type).slice(0, 10),
      by_source: groupSum(thisWeek, (r) => r.source),
      trend,
      items: thisWeek.slice(0, 200).map((d) => ({
        id: d.id, date: d.date, source: d.source, type: d.type, supplier: d.supplier_name, part_no: d.part_no,
        part_name: d.part_name, qty: Number(d.qty) || 0, disposition: d.disposition, resp: d.resp, ncr_no: d.ncr_no,
      })),
    },
    ppm: { months: ppmMonths, suppliers: ppmSuppliers.slice(0, 15) },
    ncr: {
      issued, closed,
      open: open.slice(0, 100),
      open_count: open.length,
      overdue_count: open.filter((n) => n.overdue).length,
      stages,
    },
  };
}

// ---------- 도구 ----------

const S = (props, req = []) => ({ type: 'object', properties: props, required: req, additionalProperties: false });
const str = (d) => ({ type: 'string', description: d });
const num = (d) => ({ type: 'integer', description: d });
const page = { limit: num('한 번에 받을 건수 (기본 100, 최대 1000)'), offset: num('건너뛸 건수') };

const TOOLS = [
  {
    name: 'qis_status',
    description: 'QIS 프로그램이 켜져 있는지, 버전과 주소를 확인한다.',
    inputSchema: S({}),
    run: async () => { const r = await get('', {}); return { online: true, url: BASE, name: r.name, version: r.version, api: r.api }; },
  },
  {
    name: 'qis_weekly_summary',
    description: '주간 품질 회의 자료용 요약: 그 주 불량(협력사·유형·출처별, 주별 추이), 최근 3개월 PPM, NCR(그 주 발행·종결, 미종결 단계·지연). week_start 를 주지 않으면 이번 주(월요일 시작).',
    inputSchema: S({ week_start: str('그 주의 아무 날짜 (YYYY-MM-DD). 월요일로 맞춘다'), trend_weeks: num('추이 주 수 (1~12, 기본 4)') }),
    run: weeklySummary,
  },
  {
    name: 'qis_defects',
    description: '불량 목록 (최근 발생일부터). /api/v1/defects 와 같다.',
    inputSchema: S({ from: str('발생일 시작 YYYY-MM-DD'), to: str('발생일 끝 YYYY-MM-DD'), supplier_id: str('협력사 id'), part_no: str('품번'),
                     type: str('불량 유형'), source: str('출처'), resp: str('귀책'), q: str('검색어'), ...page }),
    run: (a) => get('/defects', a),
  },
  {
    name: 'qis_ncrs',
    description: 'NCR 목록 (최근 발행일부터). /api/v1/ncrs 와 같다.',
    inputSchema: S({ from: str('발행일 시작 YYYY-MM-DD'), to: str('발행일 끝 YYYY-MM-DD'), supplier_id: str('협력사 id'), part_no: str('품번'),
                     no: str('NCR 번호'), validity: str('대책 타당성'), verify_result: str('유효성 결과'), q: str('검색어'), ...page }),
    run: (a) => get('/ncrs', a),
  },
  {
    name: 'qis_ncr',
    description: 'NCR 한 건 + 연결 불량 + 기록 원본(대책서 평가, 진행 기록).',
    inputSchema: S({ id: str('NCR id') }, ['id']),
    run: (a) => get('/ncrs/' + encodeURIComponent(a.id), {}),
  },
  {
    name: 'qis_supplier_ppm',
    description: '협력사 · 월별 입고수량 / 불량 / PPM. /api/v1/suppliers/ppm 와 같다.',
    inputSchema: S({ from: str('시작 월 YYYY-MM'), to: str('끝 월 YYYY-MM'), supplier_id: str('협력사 id'), ...page }),
    run: (a) => get('/suppliers/ppm', a),
  },
  {
    name: 'qis_suppliers',
    description: '협력사 목록.',
    inputSchema: S({ q: str('검색어'), ...page }),
    run: (a) => get('/suppliers', a),
  },
];

// ---------- MCP (JSON-RPC over stdio) ----------

function send(msg) { process.stdout.write(JSON.stringify(msg) + '\n'); }
const ok = (id, result) => send({ jsonrpc: '2.0', id, result });
const fail = (id, code, message) => send({ jsonrpc: '2.0', id, error: { code, message } });

async function handle(msg) {
  const { id, method, params } = msg;
  const isReq = id !== undefined && id !== null;
  switch (method) {
    case 'initialize':
      return ok(id, {
        protocolVersion: PROTOCOLS.includes(params && params.protocolVersion) ? params.protocolVersion : PROTOCOLS[0],
        capabilities: { tools: { listChanged: false } },
        serverInfo: { name: 'qis', title: 'QIS', version: VERSION },
        instructions: 'QIS(품질정보시스템)의 불량 · NCR · PPM 을 읽기 전용으로 조회한다. 주간 회의 자료는 qis_weekly_summary 를 쓴다.',
      });
    case 'ping':
      return ok(id, {});
    case 'tools/list':
      return ok(id, { tools: TOOLS.map(({ name, description, inputSchema }) => ({ name, description, inputSchema,
        annotations: { readOnlyHint: true, openWorldHint: false } })) });
    case 'tools/call': {
      const tool = TOOLS.find((t) => t.name === (params && params.name));
      if (!tool) return fail(id, -32602, `없는 도구: ${params && params.name}`);
      try {
        const data = await tool.run((params && params.arguments) || {});
        return ok(id, { content: [{ type: 'text', text: JSON.stringify(data) }], structuredContent: data, isError: false });
      } catch (e) {
        const err = { error: e.code || 'error', message: e.message };
        return ok(id, { content: [{ type: 'text', text: JSON.stringify(err) }], structuredContent: err, isError: true });
      }
    }
    default:
      if (method && method.startsWith('notifications/')) return undefined;
      if (isReq) return fail(id, -32601, `지원하지 않는 요청: ${method}`);
      return undefined;
  }
}

// 실행 방식과 상관없이 시작한다. Claude 데스크톱 앱의 내장 Node 는 이 파일을 다른 시작 파일에서
// 불러오므로 require.main 검사에 기대면 아무 응답도 하지 않는다. 시험에서 함수만 쓸 때는 QIS_MCP_LIB=1.
function start() {
  process.stdin.setEncoding('utf8');
  const rl = readline.createInterface({ input: process.stdin, terminal: false, crlfDelay: Infinity });
  const one = (msg) => Promise.resolve(handle(msg)).catch((e) => msg && msg.id != null && fail(msg.id, -32603, String(e && e.message)));
  rl.on('line', (line) => {
    line = line.replace(/^\uFEFF/, '').trim();
    if (!line) return;
    let msg;
    try { msg = JSON.parse(line); } catch { return fail(null, -32700, 'JSON 형식 오류'); }
    if (Array.isArray(msg)) msg.forEach(one); else one(msg);
  });
  rl.on('close', () => process.exit(0));
  process.stderr.write(`[qis-mcp] v${VERSION} 시작 · QIS 주소 ${BASE}\n`);
}

if (process.env.QIS_MCP_LIB !== '1') start();

module.exports = { handle, weeklySummary, ncrStage, TOOLS };
