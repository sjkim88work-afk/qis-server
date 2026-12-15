"""QIS MCP 서버(mcp/server.js) 시험 — python -m pytest -q tests/test_mcp.py

실제 QIS 서버(시험 데이터)를 127.0.0.1 빈 포트에 띄우고, node 로 MCP 서버를 stdio 로 실행해
initialize → tools/list → tools/call 을 주고받는다. node 가 없으면 건너뛴다.
"""
import json
import shutil
import socket
import subprocess
import threading
import time
import zipfile
from pathlib import Path

import pytest
import uvicorn

from qis.app import create_app
from qis.auth import ensure_local_user
from qis.config import Config
from qis.db import open_db
from qis.store import Store

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="node 가 없어 MCP 시험을 건너뜀")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture()
def qis_url(tmp_path):
    cfg = Config()
    cfg.data_dir = tmp_path / "data"
    cfg.backup_dir = str(tmp_path / "bk")
    cfg.data_dir.mkdir()
    db = open_db(cfg)
    admin = ensure_local_user(db, "관리자")
    st = Store(db, cfg)
    st.import_backup(admin, json.loads((ROOT / "tests/sample_backup.json").read_text(encoding="utf-8")))
    st.sync(admin, 0, [
        {"coll": "receipts", "id": "rw1", "rev": 0, "data": {"supplierId": "s1", "month": "2026-12", "qty": 10000}},
        {"coll": "defects", "id": "dw1", "rev": 0, "data": {"date": "2026-12-08", "supplierId": "s1", "partNo": "QP-1",
                                                            "qty": 5, "type": "치수", "source": "수입검사"}},
        {"coll": "defects", "id": "dw2", "rev": 0, "data": {"date": "2026-12-09", "supplierId": "s1", "partNo": "QP-1",
                                                            "qty": 3, "type": "외관", "source": "공정"}},
        {"coll": "defects", "id": "dw0", "rev": 0, "data": {"date": "2026-12-02", "supplierId": "s1", "partNo": "QP-1",
                                                            "qty": 1, "type": "외관"}},
        {"coll": "ncrs", "id": "nw1", "rev": 0, "data": {"no": "NCR-W1", "supplierId": "s1", "issueDate": "2026-12-08",
                                                         "dueDate": "2026-12-09", "title": "치수 불량"}}])
    db.close()
    app = create_app(cfg, start_backup=False)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    th.join(5)
    app.state.db.close()


class Mcp:
    def __init__(self, url):
        env = {"PATH": "", "QIS_URL": url, "QIS_TIMEOUT_MS": "5000"}
        self.p = subprocess.Popen([NODE, str(ROOT / "mcp/server.js")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  env=env, text=True, encoding="utf-8")
        self.n = 0

    def call(self, method, params=None):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()
        msg = json.loads(self.p.stdout.readline())
        assert msg["id"] == self.n
        return msg

    def tool(self, name, args=None):
        r = self.call("tools/call", {"name": name, "arguments": args or {}})["result"]
        assert json.loads(r["content"][0]["text"]) == r["structuredContent"]
        return r

    def close(self):
        self.p.stdin.close()
        self.p.wait(5)


@pytest.fixture()
def mcp(qis_url):
    m = Mcp(qis_url)
    yield m
    m.close()


def test_handshake_and_tools(mcp):
    r = mcp.call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}})
    assert r["result"]["serverInfo"]["name"] == "qis"
    assert r["result"]["protocolVersion"] == "2025-06-18"
    names = {t["name"] for t in mcp.call("tools/list")["result"]["tools"]}
    manifest = {t["name"] for t in json.loads((ROOT / "mcp/manifest.json").read_text(encoding="utf-8"))["tools"]}
    assert names == manifest
    assert "qis_weekly_summary" in names
    assert mcp.call("nope")["error"]["code"] == -32601


def test_status(mcp):
    r = mcp.tool("qis_status")
    assert not r["isError"] and r["structuredContent"]["online"] is True


def test_weekly_summary(mcp):
    s = mcp.tool("qis_weekly_summary", {"week_start": "2026-12-10"})["structuredContent"]
    assert s["week"] == {"start": "2026-12-07", "end": "2026-12-13", "month": "2026-12"}
    d = s["defects"]
    assert (d["count"], d["qty"], d["prev_count"], d["prev_qty"]) == (2, 8, 1, 1)
    assert {t["key"] for t in d["by_type"]} == {"치수", "외관"}
    assert [w["week_start"] for w in d["trend"]] == ["2026-11-16", "2026-11-23", "2026-11-30", "2026-12-07"]
    assert d["trend"][-1]["count"] == 2
    dec = [m for m in s["ppm"]["months"] if m["month"] == "2026-12"][0]
    assert dec["receipt_qty"] == 10000 and dec["ppm"] == 900          # (5+3+1) / 10000 * 1e6
    n = s["ncr"]
    assert [x["no"] for x in n["issued"]] == ["NCR-W1"]
    w1 = [x for x in n["open"] if x["no"] == "NCR-W1"][0]
    assert w1["stage"] == "대책서 대기"
    assert n["open_count"] >= 1


def test_raw_lists(mcp):
    r = mcp.tool("qis_defects", {"from": "2026-12-07", "to": "2026-12-13"})["structuredContent"]
    assert r["total"] == 2
    r = mcp.tool("qis_ncrs", {"no": "NCR-W1"})["structuredContent"]
    assert r["items"][0]["no"] == "NCR-W1"
    r = mcp.tool("qis_ncr", {"id": "없음"})
    assert r["isError"] and r["structuredContent"]["error"] == "not_found"


def test_bad_input(mcp):
    r = mcp.tool("qis_weekly_summary", {"week_start": "2026-13-01"})
    assert r["isError"] and r["structuredContent"]["error"] == "invalid"


def test_started_from_wrapper(qis_url, tmp_path):
    """Claude 앱처럼 다른 시작 파일이 require 로 불러와도 응답해야 한다 (require.main 이 이 파일이 아님)."""
    w = tmp_path / "wrapper.js"
    w.write_text(f"require({json.dumps(str(ROOT / 'mcp/server.js'))});", encoding="utf-8")
    p = subprocess.Popen([NODE, str(w)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env={"PATH": "", "QIS_URL": qis_url},
                         text=True, encoding="utf-8")
    try:
        p.stdin.write("\ufeff" + json.dumps({"jsonrpc": "2.0", "id": 0, "method": "initialize",
                                              "params": {"protocolVersion": "2099-01-01"}}) + "\r\n")
        p.stdin.write(json.dumps([{"jsonrpc": "2.0", "method": "notifications/initialized"},
                                  {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}]) + "\n")
        p.stdin.flush()
        r0 = json.loads(p.stdout.readline())
        assert r0["id"] == 0 and r0["result"]["protocolVersion"] == "2025-06-18"
        r1 = json.loads(p.stdout.readline())
        assert r1["id"] == 1 and len(r1["result"]["tools"]) == 7
    finally:
        p.stdin.close()
        p.wait(5)


def test_offline():
    m = Mcp(f"http://127.0.0.1:{_free_port()}")
    try:
        r = m.tool("qis_status")
        assert r["isError"] and r["structuredContent"]["error"] == "qis_offline"
    finally:
        m.close()


def test_only_local_url():
    m = Mcp("http://example.com")
    try:
        r = m.tool("qis_status")
        assert r["isError"] and r["structuredContent"]["error"] == "bad_url"
    finally:
        m.close()


def test_ncr_stage_rules():
    js = ("const {ncrStage}=require(process.argv[1]);const t=new Date(2026,11,14);"
          "console.log(JSON.stringify([{},{due_date:'2026-12-01'},{reply_date:'x'},{reply_date:'x',validity:'적정',verify_due:'2026-12-20'},"
          "{reply_date:'x',validity:'적정',verify_due:'2026-12-01'},{verify_result:'유효'}].map(n=>ncrStage(n,t))))")
    out = json.loads(subprocess.check_output([NODE, "-e", js, str(ROOT / "mcp/server.js")], text=True,
                                          env={"PATH": "", "QIS_MCP_LIB": "1"}))
    assert [(o["stage"], o["overdue"]) for o in out] == [
        ("대책서 대기", False), ("대책서 대기", True), ("대책 검토", False),
        ("유효성 검증", False), ("유효성 검증", True), ("종결", False)]


def test_build_mcpb(tmp_path):
    subprocess.check_call(["python3", str(ROOT / "scripts/build_mcpb.py"), str(tmp_path)])
    with zipfile.ZipFile(tmp_path / "QIS.mcpb") as z:
        assert sorted(z.namelist()) == ["manifest.json", "server.js"]
        m = json.loads(z.read("manifest.json"))
    assert m["name"] == "qis" and m["server"]["entry_point"] == "server.js"
