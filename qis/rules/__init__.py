"""업무 규칙 — 서버가 기록을 저장하기 전에 확인하는 규칙 (화면의 저장 전 확인과 같은 내용).

  checks.py   기록 한 건만 보고 판단하는 규칙 (날짜 순서 · 수량 · 필수 항목)
  docno.py    문서번호 형식 · 다음 번호 (설정 › 문서번호와 같은 계산)

적용 방식은 설정 rules_mode 로 정한다 (qis.json · python -m qis set rules_mode 값):
  warn     (기본) 저장은 하고, 화면에 알림 + 변경 이력에 규칙 번호를 남김 — 먼저 이 상태로 써 보며 이력을 확인
  enforce  규칙에 맞지 않는 저장은 거부. 새 문서의 번호가 겹치면 서버가 다음 번호로 바꿔 저장
  off      확인하지 않음

규칙은 '이번 저장으로 새로 생긴 위반'만 본다 — 예전부터 그랬던 기록의 다른 항목을 고치는 것은 막지 않는다.
"""
from .checks import Violation, check_record, new_violations
from .docno import NUMBERED, next_no

MODES = ("warn", "enforce", "off")

__all__ = ["MODES", "NUMBERED", "Violation", "check_record", "new_violations", "next_no"]
