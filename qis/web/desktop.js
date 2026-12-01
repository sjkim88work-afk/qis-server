/* QIS 데스크톱 프로그램 창 보조 — 프로그램이 화면을 보낼 때만 붙임 (index.html 은 그대로).
   · 관리 화면 → 저장 후 같은 창에서 이동
   · 보고서 · 인쇄 미리보기(window.open('') 후 document.write) → 프로그램 새 창으로
   · 첨부 열기(새 탭) → 이 PC의 기본 프로그램으로, 파일 내려받기 → 저장 위치를 묻는 창으로 */
(function(){
  'use strict';
  function api(){return window.pywebview&&window.pywebview.api}
  function withApi(fn){var a=api();if(a&&a.save_file)return fn(a);
    window.addEventListener('pywebviewready',function(){fn(api())},{once:true})}
  function say(m){if(typeof window.toast==='function')window.toast(m);else alert(m)}

  // ---- 새 창 ----
  var nativeOpen=window.open;
  window.open=function(url){
    var u=url==null?'':String(url);
    if(u===''||u==='about:blank'){
      var buf='',w={closed:false,focus:function(){},print:function(){},close:function(){w.closed=true},
        document:{open:function(){buf=''},write:function(h){buf+=h},writeln:function(h){buf+=h+'\n'},
          close:function(){var h=buf;if(!w.closed)withApi(function(a){a.open_report(h)})}}};
      return w;
    }
    if(/^\/(?!\/)/.test(u)){
      // 관리 화면 등: 보내지 않은 변경을 먼저 저장한 뒤 이 창에서 이동 ('QIS로 돌아가기'로 복귀)
      Promise.resolve(typeof window.srvSync==='function'?window.srvSync():0).catch(function(){}).then(function(){location.href=u});
      return null;
    }
    return nativeOpen.apply(window,arguments);
  };

  // ---- 첨부 열기 · 파일 내려받기 ----
  function asDataURL(href){
    return fetch(href).then(function(r){return r.blob()}).then(function(b){return new Promise(function(res,rej){
      var fr=new FileReader();fr.onload=function(){res(fr.result)};fr.onerror=function(){rej(fr.error)};fr.readAsDataURL(b)})});
  }
  function handleAnchor(a){
    var h=a.getAttribute('href')||'';
    if(/^mailto:/i.test(h)){withApi(function(x){x.open_url(h)});return true}
    if(!/^(blob:|data:)/.test(h))return false;
    var name=a.getAttribute('download');
    if(name===null&&a.target!=='_blank')return false;
    asDataURL(a.href).then(function(d){withApi(function(x){
      (name!==null?x.save_file(name||'QIS_파일',d):x.open_file(a.title||'첨부',d)).then(function(r){if(r)say(r)})})})
      .catch(function(err){say('파일을 처리하지 못했습니다: '+(err&&err.message||err))});
    return true;
  }
  document.addEventListener('click',function(e){
    var a=e.target&&e.target.closest?e.target.closest('a[href]'):null;
    if(a&&handleAnchor(a)){e.preventDefault();e.stopPropagation()}
  },true);
  // 화면에 붙이지 않은 링크의 .click() (예: SQL 내보내기)도 같은 방식으로
  var aClick=HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click=function(){if(!this.isConnected&&handleAnchor(this))return;return aClick.call(this)};
})();
