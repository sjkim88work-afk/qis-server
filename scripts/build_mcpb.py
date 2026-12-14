"""QIS MCP 확장 파일(QIS.mcpb) 만들기 — python scripts/build_mcpb.py [출력 폴더]

.mcpb 는 manifest.json 과 server.js 를 담은 zip 입니다. Claude 데스크톱 앱에서 더블클릭(또는
설정 › 확장 프로그램 › 설치)으로 설치합니다. 자세한 설명: docs/MCP_연동.md
"""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "mcp"
FILES = ("manifest.json", "server.js")


def build(out_dir: Path) -> Path:
    manifest = json.loads((SRC / "manifest.json").read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "QIS.mcpb"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in FILES:
            z.write(SRC / f, f)
    print(f"{out}  (v{manifest['version']})")
    return out


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist")
