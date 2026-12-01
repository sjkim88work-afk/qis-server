'use strict';
/* ---- 두 가지 방식으로만 열림 ----
   · QIS 프로그램 — 화면을 보낼 때 {name, server} (qisServer) 를 넣어 줌 → SRV
   · 읽기 전용 공유본 — 설정 › 데이터 · 백업 › ‘읽기 전용 공유’ 로 만든 HTML 파일. 파일 안에 데이터 (qmsShare) 가 들어 있음 → SHARE
   둘 다 아니면 = 이 파일을 직접 연 것 → 안내만 보이고 멈춤 */
const APP_SRC = (() => {
  try {
    return (
      '<!doctype html>\n' + document.documentElement.outerHTML.replace(new RegExp('<script id="qis' + 'Server"[^>]*>[\\s\\S]*?<\\/script>\\s*'), '')
    );
  } catch (e) {
    return '';
  }
})();
const SHARE = (() => {
  try {
    const e = document.getElementById('qmsShare');
    return e ? JSON.parse(e.textContent) : null;
  } catch (e) {
    return null;
  }
})();
const SRV = (() => {
  if (SHARE) return null;
  try {
    const e = document.getElementById('qisServer');
    return e ? JSON.parse(e.textContent) : null;
  } catch (e) {
    return null;
  }
})();
if (!SRV && !SHARE) {
  const d = document.createElement('div');
  d.id = 'nosrv';
  d.innerHTML = `<div class="box"><h1>QIS 프로그램에서 여세요</h1><p>이 파일을 직접 열어서는 쓸 수 없습니다 (QIS.app · QIS.exe 로 여세요).</p></div>`;
  document.body.appendChild(d);
  document.body.classList.add('nosrv');
  throw new Error('QIS: 프로그램 없이 열림 — 안내만 표시하고 멈춤');
}
const RO = !!SHARE; // 공유본 = 읽기 전용
const RO_PH = new Map(SHARE && Array.isArray(SHARE.photos) ? SHARE.photos.filter((p) => p && p.id).map((p) => [p.id, p]) : []);
