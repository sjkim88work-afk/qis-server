"""프로그램 창에 직접 그리는 작은 화면들 (서버가 뜨기 전 · 작업 중): 처음 설정 · 작업 중 · 손상 복구 · 안내."""
from __future__ import annotations

import html

CSS = """
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Malgun Gothic","맑은 고딕","Apple SD Gothic Neo",sans-serif;
background:#f3f5f8;color:#1a1f29;font-size:13px;line-height:1.5}
.wrap{max-width:720px;margin:0 auto;padding:32px 24px}
h1{font-size:18px;margin:0 0 4px}h2{font-size:13px;margin:0 0 4px}.muted{color:#5a6372;font-weight:400}
.box{background:#fff;border:1px solid #d5dae2;border-radius:4px;padding:14px 16px 16px;margin:12px 0}
label{display:block;margin:12px 0 4px;font-size:12px;font-weight:600;color:#3a4250}
input{width:100%;height:34px;padding:0 10px;border:1px solid #c9cfd8;border-radius:3px;font-size:13px;background:#fff}
input:disabled{background:#f3f5f8;color:#8a93a2}input[type=radio]{width:auto;height:auto;margin:3px 0 0;flex:none}
.row{display:grid;grid-template-columns:1fr 1fr;gap:0 12px}
.opts{border:1px solid #d5dae2;border-top:0;border-radius:3px;margin-top:8px}
.opt{display:flex;gap:8px;align-items:flex-start;margin:0;padding:7px 10px;border-top:1px solid #eceef2;font-size:13px;font-weight:400;color:#1a1f29;cursor:pointer}
.opt:has(input:checked){background:#f4f7f7}.opt b{font-weight:600}
.port{display:flex;align-items:center;gap:10px;margin-top:12px}
button{height:34px;padding:0 14px;border-radius:3px;border:1px solid #c9cfd8;background:#fff;font-size:13px;cursor:pointer}
button.p{background:#00635f;border-color:#00635f;color:#fff;font-weight:600;padding:0 18px}button:disabled{opacity:.5}
.err{color:#b91c1c;margin:10px 0;font-weight:600;white-space:pre-wrap}.ok{color:#047857}
ul{padding-left:18px;line-height:1.6}
.path{display:block;margin-top:8px;padding:6px 10px;border:1px solid #d5dae2;background:#f7f8fa;word-break:break-all;font-size:12.5px}
.kv{display:flex;gap:8px;padding:3px 0;font-size:12.5px}.kv:first-of-type{margin-top:8px}.kv>span:first-child{flex:0 0 96px;color:#5a6372}
.btns{display:flex;gap:8px;flex-wrap:wrap;margin-top:10px}.btns button{height:30px;padding:0 12px;font-size:12.5px}
.warn{margin:10px 0;padding:8px 10px;border-left:3px solid #b4530a;background:#fff8ec;font-size:12.5px}.warn[bad]{border-color:#a62a1a;background:#fdf1ef}
code{background:#eef2f7;padding:2px 6px;border-radius:3px}
.spin{width:28px;height:28px;border:3px solid #d5dae2;border-top-color:#00635f;border-radius:50%;animation:s 1s linear infinite;margin:30px 0 12px}
@keyframes s{to{transform:rotate(360deg)}}
"""


def _page(title: str, body: str, script: str = "") -> str:
    return (f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f"<style>{CSS}</style></head><body><div class=wrap>{body}</div>"
            f"<script>{script}</script></body></html>")


API_JS = """
function api(){return window.pywebview&&window.pywebview.api}
function ready(fn){if(api())fn();else window.addEventListener('pywebviewready',fn,{once:true})}
"""


def _conn_parts(*, name: str, port: int, error: str = "") -> tuple[str, str]:
    """담당자 이름 + 포트 칸과 그 스크립트 (프로그램 설정 › 접속)."""
    body = f"""
<div class=box>
  <h2>담당자</h2>
  <div class=muted>변경 이력의 '누가' 와 문서의 담당자에 쓰는 이름입니다. 로그인은 없습니다 (이 PC 에서만 열림).</div>
  <div class=row><div><label for=an>이름</label><input id=an value="{html.escape(name)}" placeholder="예: 김선중"></div></div>
</div>
<div class=box>
  <h2>포트</h2>
  <div class=muted>QIS 가 이 PC 안에서 쓰는 번호입니다. 다른 프로그램과 겹치면 바꿉니다. 같은 PC 의 엑셀 · Power BI 는
  <code>http://127.0.0.1:{int(port)}/api/v1</code> 로 읽습니다.</div>
  <div class=port><label for=pt style="margin:0">포트</label><input id=pt value="{int(port)}" style="width:90px"></div>
</div>
<div class=err id=err>{html.escape(error)}</div>
"""
    script = """
function $(i){return document.getElementById(i)}
function go(){
  var d={name:$('an').value,port:$('pt').value};
  $('go').disabled=true;$('err').textContent='바꾸는 중…';
  ready(function(){api().conn(d).then(function(r){if(r&&r.error){$('err').textContent=r.error;$('go').disabled=false}})});
}
"""
    return body, script


def _mb(n) -> str:
    if n is None:
        return "-"
    return f"{n / 1073741824:.1f}GB" if n >= 1073741824 else f"{n / 1048576:.1f}MB"


def _storage_parts(info: dict, can_move: bool = True) -> str:
    """데이터 폴더 · 자동 백업 폴더 (프로그램 설정 › 저장 위치). info = core.storage_info()."""
    e = html.escape
    last = info.get("last")
    last_txt = (f"{e(str(last.get('at', ''))[:16].replace('T', ' '))} · {'수동' if last.get('reason') == 'manual' else '자동'} · "
                f"첨부 {last.get('files_copied', 0)}개 복사") if last else "아직 없음"
    warn = []
    if info.get("data_risky"):
        warn.append(f"<div class=warn bad><b>데이터 폴더가 {e(info['data_risky'])}(으)로 보입니다.</b><br>"
                    "기록 파일이 손상될 수 있습니다. 이 PC의 디스크로 옮기고, 백업 폴더만 NAS · 공유 폴더에 두세요.</div>")
    if not info.get("backup_ok"):
        warn.append(f"<div class=warn bad><b>백업 폴더에 쓸 수 없습니다.</b><br>{e(info.get('backup_error', ''))}<br>"
                    "폴더가 연결되어 있는지 확인하거나 ‘폴더 바꾸기’ 로 다른 폴더를 고르세요. 그때까지 자동 백업이 되지 않습니다.</div>")
    elif info.get("backup_inside") or info.get("same_disk"):
        warn.append("<div class=warn><b>백업 폴더가 데이터 폴더와 같은 디스크에 있습니다.</b><br>"
                    "디스크가 고장 나면 원본과 백업을 같이 잃습니다. 다른 디스크나 NAS · 공유 폴더로 바꾸세요.</div>")
    state = "쓸 수 없음" if not info.get("backup_ok") else ("쓸 수 있음 · 데이터 폴더와 같은 디스크" if (info.get("backup_inside") or info.get("same_disk"))
                                                       else "쓸 수 있음 · 데이터 폴더와 다른 디스크")
    move = ('<button onclick="act(\'move_data\')">폴더 옮기기…</button>' if can_move else "")
    return f"""
{''.join(warn)}
<div class=box>
  <h2>데이터 폴더</h2>
  <div class=muted>기록 (qis.db) 과 사진 · 첨부 (files) 가 있는 곳입니다. 이 PC의 디스크에 두세요.</div>
  <code class=path>{e(info['data'])}</code>
  <div class=kv><span>크기</span><span>기록 {_mb(info.get('db_bytes'))} · 첨부 {_mb(info.get('files_bytes'))} ({info.get('files', 0)}개)</span></div>
  <div class=kv><span>디스크</span><span>남은 용량 {_mb(info.get('data_free'))}</span></div>
  <div class=btns>{move}<button onclick="act('open_data')">폴더 열기</button></div>
  <div class=muted style="margin-top:8px">{'옮기기: QIS를 잠시 멈추고 새 폴더로 복사한 뒤 QIS를 닫습니다. 다시 열면 새 폴더로 열립니다. 예전 폴더는 지우지 않습니다.' if can_move else '--data 옵션으로 시작한 QIS 는 여기서 옮길 수 없습니다.'}</div>
</div>
<div class=box>
  <h2>자동 백업 폴더</h2>
  <div class=muted>하루 한 번 ({int(info.get('hour', 2))}시 이후 처음 켜져 있을 때) 기록의 사본과 새 첨부를 여기에 복사합니다. 다른 디스크나 NAS · 공유 폴더를 권장합니다.</div>
  <code class=path>{e(info['backup'])}</code>
  <div class=kv><span>마지막 백업</span><span>{last_txt}</span></div>
  <div class=kv><span>보관</span><span>날짜별 사본 {int(info.get('keep', 30))}개</span></div>
  <div class=kv><span>상태</span><span>{state} · 남은 용량 {_mb(info.get('backup_free'))}</span></div>
  <div class=btns><button onclick="act('pick_backup')">폴더 바꾸기…</button><button onclick="act('backup_now')">지금 백업</button><button onclick="act('open_backup')">폴더 열기</button></div>
</div>
"""


SETTINGS_TABS = (("conn", "접속", "담당자 · 포트"), ("store", "저장 위치", "데이터 · 백업 폴더"), ("info", "정보", "버전 · 기록 파일"))


def settings_page(tab: str, *, version: str = "", msg: str = "", conn: dict | None = None, store: dict | None = None,
                  about: dict | None = None, can_move: bool = True) -> str:
    """메뉴 ‘설정 › 프로그램 설정’ — 왼쪽 메뉴로 묶음을 고름: 접속 · 저장 위치 · 정보. 한 화면에 한 묶음."""
    e = html.escape
    tab = tab if tab in [t[0] for t in SETTINGS_TABS] else "conn"
    nav = "".join(f'<a class="{"on" if k == tab else ""}" data-tab="{k}" onclick="tab(\'{k}\')"><b>{t}</b><span>{d}</span></a>'
                  for k, t, d in SETTINGS_TABS)
    js = ""
    if tab == "conn":
        c = conn or {}
        form, js = _conn_parts(name=c.get("name", ""), port=c.get("port", 8080))
        main = f"""<h1>접속</h1>
<div class=muted>‘바꾸기’ 를 누르면 적용합니다. QIS 를 잠시 다시 켭니다.</div>
{form}
<div style="display:flex;gap:8px"><button class=p id=go onclick="go()">바꾸기</button></div>"""
    elif tab == "store":
        main = f"""<h1>저장 위치</h1>
<div class=muted>데이터와 자동 백업을 두는 폴더를 따로 정합니다. 단추를 누르면 바로 적용합니다.</div>
{_storage_parts(store or {}, can_move)}"""
    else:
        a = about or {}
        rows = "".join(f"<div class=kv><span>{e(k)}</span><span>{e(str(v))}</span></div>" for k, v in a.get("rows", []))
        main = f"""<h1>정보</h1>
<div class=muted>QIS 품질정보시스템 데스크톱 프로그램</div>
<div class=box>{rows}
  <div class=btns><button onclick="act('open_logs')">기록 파일 폴더 열기</button><button onclick="act('open_data')">데이터 폴더 열기</button></div>
</div>
<div class=muted>{e(a.get('copyright', ''))}<br>오픈소스 구성요소: FastAPI · uvicorn · pywebview · sql.js 등 (NOTICE 파일 참고)</div>"""
    body = f"""<div class=side><div class=sh><b>프로그램 설정</b><span>QIS {e(version)}</span></div>
{nav}
<div class=sb><button onclick="ready(function(){{api().go_app()}})">QIS로 돌아가기</button></div></div>
<div class=main><div class=note id=msg>{e(msg)}</div>{main}</div>"""
    script = API_JS + js + """
var busy=false;
function tab(t){ready(function(){api().settings_tab(t)})}
function act(a){if(busy)return;busy=true;var m=document.getElementById('msg');
  if(a==='backup_now')m.textContent='백업하는 중…';
  ready(function(){api().storage(a).then(function(r){busy=false;if(r&&r.error)m.textContent=r.error},function(){busy=false})})}
"""
    return (f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>QIS — 프로그램 설정</title>'
            f"<style>{CSS}{SETTINGS_CSS}</style></head><body class=set>{body}<script>{script}</script></body></html>")


SETTINGS_CSS = """
body.set{display:flex;min-height:100vh}
.side{flex:0 0 168px;padding:20px 0;border-right:1px solid #d5dae2;background:#e9edf2}
.side .sh{padding:0 16px 14px}.side .sh b{display:block;font-size:15px}.side .sh span{font-size:11px;color:#5a6372}
.side a{display:block;padding:8px 12px 8px 13px;border-left:3px solid transparent;cursor:pointer}
.side a b{display:block;font-size:13px;font-weight:400}.side a span{display:block;font-size:11px;color:#5a6372}
.side a.on{border-left-color:#00635f;background:#fff}.side a.on b{font-weight:600}.side a:hover{background:#f3f5f8}.side a.on:hover{background:#fff}
.side .sb{margin:18px 12px 0;padding-top:14px;border-top:1px solid #d5dae2}.side .sb button{width:100%;height:30px;padding:0 8px;font-size:12.5px}
.main{flex:1;min-width:0;max-width:740px;padding:24px 28px 32px}
.note{min-height:0;margin:0 0 10px;font-size:12.5px;white-space:pre-wrap}.note:not(:empty){padding:8px 10px;border-left:3px solid #00635f;background:#eef5f4}
"""


def busy_page(msg: str) -> str:
    return _page("QIS", f'<div class=spin></div><h2>{html.escape(msg)}</h2><div class=muted>잠시 기다리세요. 창을 닫지 마세요.</div>')


def message_page(title: str, msg: str) -> str:
    return _page("QIS", f"<h1>{html.escape(title)}</h1><p style='white-space:pre-wrap'>{html.escape(msg)}</p>")


def recover_page(problem: str, latest: str) -> str:
    has = bool(latest)
    restore_btn = '<button class=p onclick="act(\'restore\')">최근 백업으로 복원</button>' if has else ''
    body = f"""
<h1>⚠ 지난번에 QIS가 정상적으로 닫히지 않았습니다</h1>
<p>데이터(DB)를 검사했더니 문제가 있습니다:</p><p class=err>{html.escape(problem)}</p>
<div class=box>
{f'<p>가장 최근 자동 백업: <code>{html.escape(latest)}</code></p>' if has else '<p>자동 백업 파일이 없습니다.</p>'}
<p class=muted>복원해도 지금 DB는 지우지 않고 데이터 폴더의 <code>restore_before_날짜</code> 폴더에 보관합니다.</p>
<div style="display:flex;gap:10px;flex-wrap:wrap">
{restore_btn}
<button onclick="act('open')">그대로 열기 (권장하지 않음)</button><button onclick="act('quit')">닫기</button></div>
</div><div class=err id=err></div>
"""
    script = API_JS + """
function act(c){document.querySelectorAll('button').forEach(function(b){b.disabled=true});
  ready(function(){api().recover(c).then(function(r){if(r&&r.error){document.getElementById('err').textContent=r.error;
    document.querySelectorAll('button').forEach(function(b){b.disabled=false})}})})}
"""
    return _page("QIS — 복구", body, script)
