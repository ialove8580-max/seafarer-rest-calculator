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


# ---------- 기능07: 조회·수정·삭제 ----------

def edit_record(client, record_id, start_time, end_time, record_type="REST",
                start_date="2025-09-01", crew_id="1"):
    """기록 수정 요청을 보내는 도우미 함수"""
    return client.post(f"/records/{record_id}/edit", data={
        "crew_id": crew_id, "record_type": record_type, "start_date": start_date,
        "start_time": start_time, "end_time": end_time,
    }, follow_redirects=True)


def test_edit_overlap_with_itself_ok(client):
    """수정할 때 원래 자기 자신의 시간과 겹치는 것은 오류가 아니다."""
    add_record(client, "22:00", "06:00")                 # 1번 기록
    res = edit_record(client, 1, "23:00", "07:00")       # 원래 시간과 겹치게 수정
    assert "기록을 수정했습니다" in res.get_data(as_text=True)
    rows = all_records()
    assert len(rows) == 1
    assert rows[0]["start_dt"] == "2025-09-01 23:00"
    assert rows[0]["end_dt"] == "2025-09-02 07:00"


def test_edit_overlap_with_other_rejected(client):
    """수정한 시간이 다른 기록과 겹치면 오류이고 DB는 바뀌지 않는다."""
    add_record(client, "22:00", "06:00")                                  # 1번
    add_record(client, "06:00", "12:00", record_type="WORK", start_date="2025-09-02")  # 2번
    res = edit_record(client, 2, "05:00", "12:00", record_type="WORK", start_date="2025-09-02")
    html = res.get_data(as_text=True)
    assert "기존 기록과 시간이 겹칩니다: 휴식 2025-09-01 22:00 ~ 2025-09-02 06:00" in html
    assert 'value="05:00"' in html  # 입력값 유지
    assert all_records()[1]["start_dt"] == "2025-09-02 06:00"


def test_edit_cannot_change_crew(client):
    """폼에 다른 선원 번호를 보내도 선원은 바뀌지 않는다."""
    client.post("/crew/new", data={"vessel_name": "가상호", "name": "김철수", "rank": "갑판원"})
    add_record(client, "08:00", "12:00", record_type="WORK")
    edit_record(client, 1, "08:00", "13:00", record_type="WORK", crew_id="2")
    assert all_records()[0]["crew_id"] == 1
    assert all_records()[0]["end_dt"] == "2025-09-01 13:00"


def test_edit_not_found(client):
    assert client.get("/records/999/edit").status_code == 404


def test_delete_returns_to_filtered_list(client):
    add_record(client, "08:00", "12:00", record_type="WORK")
    add_record(client, "12:00", "20:00")
    assert client.get("/records/1/delete").status_code == 405  # GET은 허용 안 함

    res = client.post("/records/1/delete?crew_id=1&record_type=REST")
    # 원래 보던 필터 상태의 목록 주소로 돌아간다
    assert res.status_code == 302
    assert "crew_id=1" in res.headers["Location"]
    assert "record_type=REST" in res.headers["Location"]
    assert len(all_records()) == 1


def test_list_filters_and_totals(client):
    add_record(client, "08:00", "12:00", record_type="WORK")                       # 4시간
    add_record(client, "12:00", "20:00")                                           # 8시간
    add_record(client, "08:00", "10:30", record_type="WORK", start_date="2025-09-03")  # 2.5시간

    html = client.get("/records?crew_id=1").get_data(as_text=True)
    assert "근무 합계 6.5시간" in html
    assert "휴식 합계 8시간" in html

    # 구분 필터
    html = client.get("/records?crew_id=1&record_type=REST").get_data(as_text=True)
    assert "근무 합계 0시간" in html
    assert "2025-09-01 12:00" in html
    assert "2025-09-01 08:00" not in html

    # 기간 필터
    html = client.get("/records?crew_id=1&date_from=2025-09-02&date_to=2025-09-03").get_data(as_text=True)
    assert "근무 합계 2.5시간" in html
    assert "2025-09-01 08:00" not in html

    # 결과 없음
    html = client.get("/records?crew_id=1&date_from=2025-10-01").get_data(as_text=True)
    assert "조건에 맞는 기록이 없습니다" in html
