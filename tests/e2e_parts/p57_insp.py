"""화면 시험 — 메인화면 · 대분류 · 정기검사: 대상 부품 · 검사 등록 · 불합격 → 불량 연결 · 할 일 · 진행 현황 · 삭제 되돌리기
   실행: python tests/e2e_browser.py tests/sample_backup.json --only insp"""
from e2e_lib import ok, settle


def run(c):
    A, B = c.A, c.B
    r = A.evaluate("""async () => {
      mfDirty=false;closeModal(true);const wait=ms=>window.__settle(ms),q=s=>document.querySelector(s),o={};window.askConfirm=async()=>true;
      go('home');await wait(200);
      o.gh=[...document.querySelectorAll('#nav .gh')].map(e=>e.textContent).join();
      o.cards=[...document.querySelectorAll('.kgs .kg h4')].map(e=>e.firstChild.textContent.trim());
      o.first=TABS[0][0];
      // 대상 부품 추가 → 미검사(도래)
      go('insp');await wait(200);inspAddTarget();await wait(150);q('#mf').partNo.value='QP-10299';q('#mf').inspCycle.value='6';inspSaveTarget();await wait(400);
      const p=partByNo('QP-10299');o.cycle=p.inspCycle;o.st0=inspState(p);
      // 합격 검사 (8개월 전) → 예정일 지남 → 지연
      editInsp(null,{partNo:'QP-10299'});await wait(150);let f=q('#mf');f.date.value=addMonths(today(),-8);f.it_look.value='합격';f.inspector.value='김작성';f.note.value='치수 12항목 확인';
      await saveInsp();await wait(500);
      o.st1=inspState(p);o.due1=inspDue(p)===addMonths(addMonths(today(),-8),6);o.lateN=inspLateN();
      o.dash=inspDashItems().includes('정기검사 지연');o.prog=progCases().some(c=>c.kind==='insp'&&c.late.length);
      // 불합격 검사 → 불량 등록 창 (품번 · 협력사 · 출처 채워짐) → 저장 → 검사 기록에 연결
      editInsp(null,{partNo:'QP-10299'});await wait(150);f=q('#mf');f.date.value=today();f.it_look.value='불합격';f.note.value='외경 치수 초과';
      await saveInsp();await wait(600);
      const mf=q('#mf');o.form={on:q('#modal').classList.contains('on'),title:q('#mt').textContent,partNo:mf.partNo.value,source:mf.source.value,sup:mf.supplierId.value};
      if(mf.qty)mf.qty.value='2';if(mf.type&&!mf.type.value)mf.type.value='치수';const n0=db.defects.length;saveDefect();await wait(800);
      const ng=inspAll().find(x=>x.result==='불합격'),d=db.defects.find(x=>x.source==='정기검사');
      o.defAdded=db.defects.length-n0;o.linked=!!d&&ng.defectId===d.id;o.st2=inspState(p);o.next=inspNext(p).next;o.items=ng.items&&ng.items.look.s==="불합격"&&ng.items.mat.s==="합격";
      mfDirty=false;closeModal(true);
      // 이력 창 · 삭제 → 되돌리기
      inspHistory('QP-10299');await wait(400);o.hist=document.querySelectorAll('#modal tbody tr').length;o.histLink=!!q('#modal a.lk[onclick^="editDefect"]');
      const nI=inspAll().length;await delInsp(ng.id);await wait(400);o.afterDel=inspAll().length;doUndo();await wait(600);o.afterUndo=inspAll().length;
      mfDirty=false;closeModal(true);o.ng=ng.id;return o}""")
    ok(r["first"] == "home" and r["gh"] == "이슈 관리,부적합 관리,정기검사 관리,분석,관리", f"메인화면이 첫 화면 · 대분류 묶음 5개 ({r['gh']})")
    ok(r["cards"] == ["이슈 관리", "부적합 관리", "정기검사 관리"], f"메인화면 대분류 카드 3개 ({r['cards']})")
    ok(r["cycle"] == 6 and r["st0"] == "none", "대상 부품 추가 → 주기 6개월 · 검사 기록 없음(미검사)")
    ok(r["st1"] == "late" and r["due1"] and r["lateN"] == 1 and r["dash"] and r["prog"], "8개월 전 합격 → 다음 예정일 = 검사일 + 6개월 → 지연 (메뉴 뱃지 · 할 일 · 진행 현황)")
    ok(r["form"]["on"] and r["form"]["title"] == "불량 등록" and r["form"]["partNo"] == "QP-10299" and r["form"]["source"] == "정기검사" and r["form"]["sup"] == "s3",
       f"불합격 저장 → 불량 등록 창이 품번 · 협력사 · 출처 채워진 채 열림 ({r['form']})")
    ok(r["defAdded"] == 1 and r["linked"] and r["st2"] == "ng" and r["next"] == "재검사" and r["items"], "불량 저장 → 검사 기록에 연결 · 상태는 재검사 · 항목별 결과 저장")
    ok(r["hist"] == 2 and r["histLink"], "이력 창: 검사 2건 · 연결된 불량 링크")
    ok(r["afterDel"] == 1 and r["afterUndo"] == 2, "검사 기록 삭제 → 되돌리기")
    # 다른 창에도 반영
    B.evaluate("srvSync()"); settle(B, 800)
    ok(B.evaluate("inspAll().length") == 2 and B.evaluate("partByNo('QP-10299').inspCycle") == 6, "정기검사 기록 · 주기가 다른 창에도 반영")
    # 기준정보: 품번 검색 → 그 품번이 들어가는 차종 전부 (기준정보 차종 + BOM 에서 쓰는 제품의 차종)
    m = A.evaluate("""async () => {const bk=JSON.stringify(db.bom),p=partByNo('QP-10299'),pm=p.model;p.model='C/O';
      db.bom={fg:{},rows:[{fgNo:'FG-A',model:'NE',partNo:'QP-10299',qty:1,level:1},{fgNo:'FG-B',model:'MX5',partNo:'QP-10299',qty:1,level:1}],updatedAt:'t'+Date.now()};
      go('master');msState.pq='QP-10299';msState.pmodel='';msRefreshPart();await window.__settle(200);
      const tr=[...document.querySelectorAll('#msPart tbody tr')].find(t=>t.textContent.includes('QP-10299')),o={cell:tr?tr.children[2].textContent.trim():''};
      msState.pq='';msState.pmodel='MX5';msRefreshPart();o.byModel=document.querySelector('#msPart').textContent.includes('QP-10299');
      db.bom=JSON.parse(bk);p.model=pm;msState.pmodel='';go('home');return o}""")
    ok(m["cell"] == "공용 2 MX5 NE" and m["byModel"], f"기준정보 품번 검색 → 들어가는 차종 전부 표시 · 차종 필터에도 걸림 ({m})")
    # 업무 흐름 점검(2026-12) 고침: 대기값 누수 · 재질/중금속 심각도 · 이슈 종결 대기 · 대시보드 지연 필터
    w = A.evaluate("""async () => {const o={};
      issPend={iid:'zz'};editDefect(null,null,{partNo:'QP-10299'});o.leak=issPend;mfDirty=false;closeModal(true);
      const r={id:'t-insp',partNo:'QP-10299',date:today(),result:'불합격',items:{hm:{s:'불합격'}}};inspAll().push(r);
      const ed=editDefect;let pre=null;editDefect=(a,b,p)=>{pre=p};inspToDefect(r.id);editDefect=ed;o.impact=pre&&pre.sev&&pre.sev.impact;o.pend=inspPend&&inspPend.id;
      inspPend=null;db.inspections=inspAll().filter(x=>x!==r);
      const d=db.defects.find(x=>isDone(x)&&!x.caseId&&(!x.ncrId||ncrStatus(db.ncrs.find(n=>n.id===x.ncrId)||{})==='종결'));
      if(d){const i={id:'t-iss',no:'ISS-T',title:'t',defectIds:[d.id],logs:[]};db.issues.push(i);o.st=issStatus(i);o.dash=issDashItems().includes('이슈 종결 대기');
        o.wait=issCloseWait(i);db.issues=db.issues.filter(x=>x!==i)}
      state.pf={done:true,q:'zz',stale:'14',sup:'s1'};dashGo('late');await window.__settle(200);o.pf=[state.pf.late,state.pf.done,state.pf.q,state.pf.stale,state.pf.sup].join('|');
      state.pf=null;go('home');return o}""")
    ok(w["leak"] is None, "불량 창을 열 때 앞서 취소된 이슈 연결 대기값이 남지 않음")
    ok(w["impact"] == 4 and w["pend"] == "t-insp", f"정기검사 중금속 불합격 → 불량 심각도 영향도 4 · 검사 연결 대기 ({w})")
    ok(w.get("st", "종결 대기") == "종결 대기" and w.get("dash", True) and w.get("wait", True), f"후속 건이 다 끝난 이슈 → 종결 대기 · 할 일에 표시 ({w})")
    ok(w["pf"] == "1|false|||", f"대시보드 지연 → 진행 현황의 남은 필터를 풀고 지연만 ({w['pf']})")
    # 업무 흐름 점검 2차: 회수 나눠 받기 · 신속대응 ↔ 이슈 · 불량
    v = A.evaluate("""async () => {const o={};
      const d={claim:{recvs:[{date:'2026-01-05',amt:100},{date:'2026-02-03',amt:50}]}};o.recv=[recvIn(d,'2026-01'),recvIn(d,'2026-02')].join();
      curClaim={reqAmt:200,recvs:[{date:'',amt:'30'},{date:'2026-01-01',amt:'20'},{date:'2026-01-02',amt:''}]};const c=claimOut();o.out=[c.recvAmt,c.recvs.length,c.recvs[0].date===today(),c.recvDate].join();curClaim={};
      const i={id:'t-i2',no:'ISS-T2',title:'t',defectIds:[],logs:[]};db.issues.push(i);
      const r={id:'t-qq',no:'QQ-T',date:today(),partNo:'QP-10299',part:'부품',issue:'문제',line:'L1',issueId:'t-i2',crit:{},logs:[]};db.qrqcs.push(r);
      o.links=issLinks(i).qs.length;o.st=issStatus(i);
      qqToDefect('t-qq');await window.__settle(150);o.form=document.querySelector('#mf [name=partNo]').value;o.pend=(qqPend||{}).id+'|'+(issPend||{}).iid;
      mfDirty=false;closeModal(true);qqPend={id:'t-qq'};const fd={id:'t-d',date:today(),partNo:'QP-10299'};o.lab=qqAfterDefect(fd);o.linked=fd.qrqcId==='t-qq'&&r.defectIds.includes('t-d');
      issPend=null;db.qrqcs=db.qrqcs.filter(x=>x!==r);db.issues=db.issues.filter(x=>x!==i);go('home');return o}""")
    ok(v["recv"] == "100,50", f"회수 나눠 받기 → 받은 달마다 COPQ 회수 ({v['recv']})")
    ok(v["out"].startswith("50,2,true,"), f"회수 줄: 빈 금액 줄은 빼고 · 날짜 비우면 오늘 · 합계 저장 ({v['out']})")
    ok(v["links"] == 1 and v["st"] == "분류 완료", f"이슈에 이어진 신속대응 → 후속 건 · 진행 중이면 분류 완료 ({v})")
    ok(v["form"] == "QP-10299" and v["pend"] == "t-qq|t-i2", f"신속대응 → 불량 등록 창 (품번 채움 · 신속대응 · 이슈 연결 대기) ({v['pend']})")
    ok(v["lab"] == "신속대응 QQ-T" and v["linked"], "불량 저장 → 신속대응과 서로 연결")
    # 정리: 검사 기록 · 불량 · 주기를 지워 다른 시험에 영향 없게
    A.evaluate("""async () => {window.askConfirm=async()=>true;const d=db.defects.find(x=>x.source==='정기검사');if(d){removeRec('defects',d.id)}
      inspAll().slice().forEach(r=>removeRec('inspections',r.id));const p=partByNo('QP-10299');p.inspCycle='';touch(p);save();go('home')}""")
    settle(A, 800)
