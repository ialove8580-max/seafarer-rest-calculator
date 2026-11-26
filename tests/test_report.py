# tests/test_report.py - 결과 확인 화면(기능06) 테스트
import os
import sys

import pytest

# 프로젝트 폴더(app.py가 있는 곳)를 import 경로에 추가한다
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db  # noqa: E402
import seed_data  # noqa: E402
from app import app  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    """테스트마다 임시 DB를 만들고 가상 데이터(seed_data)를 넣어 둔다."""
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    seed_data.seed()   # 선원 1번 김항해, 2번 이선우, 3번 박파도
    app.config["TESTING"] = True
    return app.test_client()


def test_report_without_crew(client):
    """선원을 고르지 않아도 화면은 열리고 선택 안내가 보인다."""
    res = client.get("/report")
    assert res.status_code == 200
    assert "결과를 볼 선원을 선택해 주세요" in res.get_data(as_text=True)


def test_report_shows_fail(client):
    """이선우(2번)의 결과 화면에 '미충족' 판정과 사유가 보인다."""
    res = client.get("/report?crew_id=2")
    html = res.get_data(as_text=True)
    assert res.status_code == 200
    assert "미충족" in html
    assert "부족" in html                 # 사유 칸의 부족 시간 설명
    # 기간을 비우면 첫 기록일~마지막 기록일로 채워진다
    assert 'value="2025-09-01"' in html
    assert 'value="2025-10-01"' in html
    assert "31일" in html                 # 조회 일수


def test_report_fail_filter(client):
    """'미충족만' 필터를 누르면 9/10(미충족)은 보이고 9/14(충족)는 안 보인다."""
    html = client.get("/report?crew_id=2&result=FAIL").get_data(as_text=True)
    assert "2025-09-10" in html
    assert "<td class=\"text-nowrap\">2025-09-14</td>" not in html


def test_report_day_without_records(client):
    """기록이 하나도 없는 날(박파도 9/12)도 미기록 24시간, 기록 부족으로 나온다."""
    html = client.get(
        "/report?crew_id=3&date_from=2025-09-12&date_to=2025-09-12").get_data(as_text=True)
    assert "2025-09-12" in html
    assert ">24<" in html                 # 미기록 24시간
    assert "기록 없는 시간" in html
    assert "기록 부족" in html


def test_report_bad_period(client):
    """시작일이 종료일보다 늦으면 오류 문구를 보여 준다."""
    html = client.get(
        "/report?crew_id=1&date_from=2025-09-10&date_to=2025-09-01").get_data(as_text=True)
    assert "시작일이 종료일보다 늦습니다" in html
