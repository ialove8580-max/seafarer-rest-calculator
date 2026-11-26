# tests/test_dashboard.py - 선원별 휴식시간 대시보드(9단계) 테스트
import os
import sys

import pytest

# 프로젝트 폴더(app.py가 있는 곳)를 import 경로에 추가한다
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db  # noqa: E402
import seed_data  # noqa: E402
from app import app, calc_compliance_rate, make_summary  # noqa: E402
from rest_calc import FAIL, LACK, OK  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    """테스트마다 임시 DB를 만들고 가상 데이터(seed_data)를 넣어 둔다."""
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    seed_data.seed()   # 선원 1번 김항해, 2번 이선우, 3번 박파도
    app.config["TESTING"] = True
    return app.test_client()


def test_dashboard_returns_200(client):
    """선원을 고르지 않아도 /dashboard 화면이 열린다."""
    res = client.get("/dashboard")
    assert res.status_code == 200
    assert "대시보드를 볼 선원을 선택해 주세요" in res.get_data(as_text=True)


def test_dashboard_with_crew(client):
    """선원을 고르면 차트 데이터, 미충족 목록, 비교표가 보인다."""
    res = client.get("/dashboard?crew_id=2")
    html = res.get_data(as_text=True)
    assert res.status_code == 200
    assert "const chartData" in html               # tojson으로 넘긴 차트 데이터
    assert 'value="2025-09-01"' in html            # 기간을 비우면 첫 기록일로 채움
    assert "/report?crew_id=2&amp;date_from=2025-09-10&amp;date_to=2025-09-10" in html
    assert "전체 선원 비교" in html
    assert "김항해" in html and "박파도" in html


def test_compliance_rate_75():
    """충족 3일, 미충족 1일, 기록 부족 5일 → 준수율 75% (기록 부족은 제외)"""
    rows = [{"judgement": OK}] * 3 + [{"judgement": FAIL}] + [{"judgement": LACK}] * 5
    summary = make_summary(rows)
    assert summary["ok"] == 3
    assert summary["fail"] == 1
    assert summary["lack"] == 5
    assert summary["rate"] == 75


def test_compliance_rate_zero_denominator():
    """충족·미충족이 모두 0일이면 계산할 수 없다 (화면에는 '판정 불가')."""
    assert calc_compliance_rate(0, 0) is None
