# tests/test_records.py - 기록 입력·목록 화면(기능02) 테스트
import os
import sys

import pytest

# 프로젝트 폴더(app.py가 있는 곳)를 import 경로에 추가한다
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db  # noqa: E402
from app import app  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    """테스트마다 임시 DB를 만들고 가상 선원 1명을 등록해 둔다."""
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    db.init_db()
    app.config["TESTING"] = True
    c = app.test_client()
    c.post("/crew/new", data={"vessel_name": "가상호", "name": "홍길동", "rank": "1항사"})
    return c


def add_record(client, start_time, end_time, record_type="REST", start_date="2025-09-01"):
    """기록 저장 요청을 보내는 도우미 함수"""
    return client.post("/records/new", data={
        "crew_id": "1", "record_type": record_type, "start_date": start_date,
        "start_time": start_time, "end_time": end_time,
    }, follow_redirects=True)


def all_records():
    conn = db.get_connection()
    rows = conn.execute("SELECT * FROM records ORDER BY start_dt").fetchall()
    conn.close()
    return rows


def test_save_midnight_record(client):
    """22:00~06:00 기록이 다음 날 06:00 종료로 저장되고 목록에 8시간으로 보인다."""
    res = add_record(client, "22:00", "06:00")
    html = res.get_data(as_text=True)
    assert "기록을 저장했습니다" in html
    # 저장 후 같은 선원이 선택된 폼으로 돌아오고, 다음 시작이 미리 채워진다
    assert 'value="1" selected' in html
    assert 'value="2025-09-02"' in html
    assert 'value="06:00"' in html

    rows = all_records()
    assert len(rows) == 1
    assert rows[0]["start_dt"] == "2025-09-01 22:00"
    assert rows[0]["end_dt"] == "2025-09-02 06:00"

    html = client.get("/records?crew_id=1").get_data(as_text=True)
    assert "2025-09-02 06:00" in html
    assert "(다음 날)" in html
    assert ">8<" in html


def test_overlap_rejected_and_input_kept(client):
    add_record(client, "22:00", "06:00")
    res = add_record(client, "05:00", "07:00", record_type="WORK", start_date="2025-09-02")
    html = res.get_data(as_text=True)
    assert "기존 기록과 시간이 겹칩니다: 휴식 2025-09-01 22:00 ~ 2025-09-02 06:00" in html
    assert 'value="05:00"' in html  # 입력값 유지
    assert 'value="07:00"' in html
    assert len(all_records()) == 1


def test_touching_saved(client):
    add_record(client, "22:00", "06:00")
    add_record(client, "06:00", "12:00", record_type="WORK", start_date="2025-09-02")
    assert len(all_records()) == 2


def test_server_rejects_bad_minutes(client):
    """브라우저 검사를 건너뛰고 보내도 서버에서 30분 단위를 검사한다."""
    res = add_record(client, "08:10", "12:00")
    assert "30분 단위" in res.get_data(as_text=True)
    assert len(all_records()) == 0


def test_unknown_crew(client):
    res = client.post("/records/new", data={
        "crew_id": "99", "record_type": "WORK", "start_date": "2025-09-01",
        "start_time": "08:00", "end_time": "12:00"})
    assert "선택한 선원을 찾을 수 없습니다." in res.get_data(as_text=True)
    assert len(all_records()) == 0
