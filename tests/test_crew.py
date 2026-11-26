# tests/test_crew.py - 선원 관리(기능01) 테스트
import os
import sys

import pytest

# 프로젝트 폴더(app.py가 있는 곳)를 import 경로에 추가한다
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db  # noqa: E402
from app import app  # noqa: E402
from validation import validate_crew  # noqa: E402


@pytest.fixture
def client(tmp_path, monkeypatch):
    """테스트마다 임시 DB 파일을 새로 만들어 쓴다. (실제 rest.db는 건드리지 않음)"""
    monkeypatch.setattr(db, "DB_PATH", str(tmp_path / "test.db"))
    db.init_db()
    app.config["TESTING"] = True
    return app.test_client()


def add_crew(client, vessel="가상호", name="홍길동", rank="1항사"):
    """선원 등록 요청을 보내는 도우미 함수"""
    return client.post("/crew/new", data={"vessel_name": vessel, "name": name, "rank": rank},
                       follow_redirects=True)


def count(table):
    """테이블의 행 개수를 센다."""
    conn = db.get_connection()
    n = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    conn.close()
    return n


# ---------- 검증 함수 ----------

def test_validate_ok():
    assert validate_crew({"vessel_name": "가상호", "name": "홍길동", "rank": "선장"}) == []


def test_validate_empty():
    errors = validate_crew({"vessel_name": "", "name": "", "rank": ""})
    assert len(errors) == 3


def test_validate_too_long():
    errors = validate_crew({"vessel_name": "가" * 51, "name": "나" * 51, "rank": "선장"})
    assert len(errors) == 2
    # 50자는 허용
    assert validate_crew({"vessel_name": "가" * 50, "name": "나" * 50, "rank": "선장"}) == []


def test_validate_bad_rank():
    errors = validate_crew({"vessel_name": "가상호", "name": "홍길동", "rank": "선주"})
    assert errors == ["직책은 목록에 있는 값만 선택할 수 있습니다."]


# ---------- 화면 ----------

def test_empty_list(client):
    res = client.get("/crew")
    assert "등록된 선원이 없습니다" in res.get_data(as_text=True)


def test_create(client):
    res = add_crew(client)
    html = res.get_data(as_text=True)
    assert "선원을 등록했습니다" in html
    assert "홍길동" in html
    assert count("crew") == 1


def test_create_error_keeps_input(client):
    res = add_crew(client, vessel="가상호", name="", rank="1항사")
    html = res.get_data(as_text=True)
    assert "선원 이름을 입력해 주세요." in html
    assert 'value="가상호"' in html          # 입력했던 선박명 유지
    assert 'value="1항사" selected' in html  # 선택했던 직책 유지
    assert count("crew") == 0


def test_create_duplicate(client):
    add_crew(client)
    res = add_crew(client, rank="선장")
    assert "이미 등록되어 있습니다" in res.get_data(as_text=True)
    assert count("crew") == 1
    # 다른 선박의 같은 이름은 허용
    add_crew(client, vessel="연습호")
    assert count("crew") == 2


def test_edit(client):
    add_crew(client)
    res = client.post("/crew/1/edit", data={"vessel_name": "가상호", "name": "홍길동", "rank": "선장"},
                      follow_redirects=True)
    html = res.get_data(as_text=True)
    assert "정보를 수정했습니다" in html
    assert "선장" in html


def test_edit_duplicate(client):
    add_crew(client, name="홍길동")
    add_crew(client, name="김철수")
    # 김철수(2번)를 홍길동으로 바꾸려 하면 중복 오류
    res = client.post("/crew/2/edit", data={"vessel_name": "가상호", "name": "홍길동", "rank": "1항사"})
    assert "이미 등록되어 있습니다" in res.get_data(as_text=True)


def test_edit_not_found(client):
    assert client.get("/crew/999/edit").status_code == 404


def test_delete_get_not_allowed(client):
    add_crew(client)
    assert client.get("/crew/1/delete").status_code == 405
    assert count("crew") == 1


def test_delete_cascade(client):
    """선원을 지우면 그 선원의 근무·휴식 기록도 함께 지워지는지 확인 (ON DELETE CASCADE)"""
    add_crew(client)
    conn = db.get_connection()
    conn.execute("INSERT INTO records (crew_id, record_type, start_dt, end_dt) "
                 "VALUES (1, 'WORK', '2026-01-01 08:00', '2026-01-01 12:00')")
    conn.commit()
    conn.close()
    assert count("records") == 1

    res = client.post("/crew/1/delete", follow_redirects=True)
    assert "삭제했습니다" in res.get_data(as_text=True)
    assert count("crew") == 0
    assert count("records") == 0


# ---------------------------------------------------------------
# 존재하지 않는 선원·기록 번호로 접근했을 때 (11단계 점검에서 추가)
# ---------------------------------------------------------------
def test_unknown_crew_shows_korean_404(client):
    """없는 선원 번호로 수정 화면에 들어가면 한글 안내가 있는 404 화면이 나온다."""
    res = client.get("/crew/999/edit")
    html = res.get_data(as_text=True)
    assert res.status_code == 404
    assert "페이지를 찾을 수 없습니다" in html
    assert "Not Found" not in html


def test_get_on_delete_url_shows_korean_405(client):
    """삭제 주소를 주소창에 직접 입력(GET)하면 한글 안내가 있는 405 화면이 나온다."""
    add_crew(client)
    res = client.get("/crew/1/delete")
    assert res.status_code == 405
    assert "허용되지 않은 요청입니다" in res.get_data(as_text=True)
    assert count("crew") == 1   # 삭제되지 않았다


def test_too_big_id_does_not_crash(client):
    """SQLite 정수 범위를 넘는 번호를 넣어도 500 오류 없이 처리된다."""
    add_crew(client)   # 선원이 있어야 기록 입력 폼(오류 안내 포함)이 보인다
    big = "99999999999999999999"
    assert client.get(f"/crew/{big}/edit").status_code == 404
    assert client.get(f"/records/{big}/edit").status_code == 404
    for page in ["/records", "/report", "/dashboard"]:
        assert client.get(f"{page}?crew_id={big}").status_code == 200
    res = client.post("/records/new", data={
        "crew_id": big, "record_type": "REST", "start_date": "2025-09-01",
        "start_time": "08:00", "end_time": "09:00"})
    assert res.status_code == 200
    assert "선택한 선원을 찾을 수 없습니다" in res.get_data(as_text=True)
