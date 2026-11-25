# tests/test_validation.py - 근무·휴식 기록 검증(기능02) 테스트
# DB 없이 validation.py의 순수 함수만 검사한다.
import os
import sys

# 프로젝트 폴더(validation.py가 있는 곳)를 import 경로에 추가한다
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from validation import (  # noqa: E402
    SAME_TIME_ERROR, build_record_period, find_overlaps, is_next_day,
    overlap_errors, record_hours, validate_record,
)


def make_data(start_time="08:00", end_time="12:00", start_date="2025-09-01"):
    """정상 입력값을 만들고, 필요한 값만 바꿔 쓰는 도우미 함수"""
    return {"crew_id": "1", "record_type": "WORK", "start_date": start_date,
            "start_time": start_time, "end_time": end_time}


def make_record(start_dt, end_dt, record_type="WORK"):
    """기존 기록 하나를 딕셔너리로 만든다. (DB 행 대신 사용)"""
    return {"record_type": record_type, "start_dt": start_dt, "end_dt": end_dt}


# ---------- 정상 입력 ----------

def test_valid_input():
    assert validate_record(make_data()) == []


# ---------- 자정 넘김 ----------

def test_midnight_crossing():
    """22:00 → 06:00 이면 종료는 다음 날 06:00, 길이는 8시간"""
    assert validate_record(make_data("22:00", "06:00")) == []
    start_dt, end_dt = build_record_period("2025-09-01", "22:00", "06:00")
    assert start_dt == "2025-09-01 22:00"
    assert end_dt == "2025-09-02 06:00"
    assert record_hours(start_dt, end_dt) == 8
    assert is_next_day(start_dt, end_dt)


def test_midnight_crossing_month_end():
    """월말·연말에도 날짜가 올바르게 넘어간다."""
    assert build_record_period("2025-12-31", "23:00", "01:30") == \
        ("2025-12-31 23:00", "2026-01-01 01:30")


def test_same_day():
    start_dt, end_dt = build_record_period("2025-09-01", "08:00", "12:30")
    assert end_dt == "2025-09-01 12:30"
    assert record_hours(start_dt, end_dt) == 4.5
    assert not is_next_day(start_dt, end_dt)


def test_end_at_midnight():
    """종료 00:00은 다음 날 00:00이다."""
    assert build_record_period("2025-09-01", "20:00", "00:00") == \
        ("2025-09-01 20:00", "2025-09-02 00:00")


# ---------- 시작 = 종료 ----------

def test_same_start_end_error():
    assert validate_record(make_data("08:00", "08:00")) == [SAME_TIME_ERROR]


# ---------- 30분 단위 ----------

def test_not_30_minute_unit():
    errors = validate_record(make_data("08:15", "12:00"))
    assert len(errors) == 1
    assert "30분 단위" in errors[0]

    errors = validate_record(make_data("08:00", "12:45"))
    assert len(errors) == 1
    assert "30분 단위" in errors[0]


def test_30_minute_unit_ok():
    assert validate_record(make_data("08:30", "12:30")) == []


# ---------- 필수 항목·형식 ----------

def test_required_fields():
    data = {"crew_id": "", "record_type": "", "start_date": "",
            "start_time": "", "end_time": ""}
    assert len(validate_record(data)) == 5


def test_bad_formats():
    data = {"crew_id": "abc", "record_type": "SLEEP", "start_date": "2025-13-40",
            "start_time": "25:00", "end_time": "아침"}
    assert len(validate_record(data)) == 5


# ---------- 겹침 / 맞닿음 ----------

EXISTING = [make_record("2025-09-01 22:00", "2025-09-02 06:00", "REST")]


def test_overlap_error():
    # 새 기록 05:00~07:00 은 기존 22:00~다음 날 06:00과 1시간 겹친다
    overlaps = find_overlaps("2025-09-02 05:00", "2025-09-02 07:00", EXISTING)
    assert len(overlaps) == 1
    errors = overlap_errors(overlaps)
    assert errors == ["기존 기록과 시간이 겹칩니다: 휴식 2025-09-01 22:00 ~ 2025-09-02 06:00"]


def test_overlap_inside_and_covering():
    # 기존 기록 안쪽에 쏙 들어가는 경우
    assert find_overlaps("2025-09-02 01:00", "2025-09-02 02:00", EXISTING)
    # 기존 기록을 완전히 덮는 경우
    assert find_overlaps("2025-09-01 20:00", "2025-09-02 08:00", EXISTING)
    # 완전히 같은 경우
    assert find_overlaps("2025-09-01 22:00", "2025-09-02 06:00", EXISTING)


def test_touching_allowed():
    # 기존 종료(06:00) = 새 시작(06:00) → 허용
    assert find_overlaps("2025-09-02 06:00", "2025-09-02 12:00", EXISTING) == []
    # 새 종료(22:00) = 기존 시작(22:00) → 허용
    assert find_overlaps("2025-09-01 18:00", "2025-09-01 22:00", EXISTING) == []


def test_overlap_several_records():
    """여러 기록과 겹치면 겹치는 기록을 모두 알려 준다."""
    records = [
        make_record("2025-09-01 08:00", "2025-09-01 12:00"),
        make_record("2025-09-01 12:00", "2025-09-01 13:00", "REST"),
        make_record("2025-09-01 13:00", "2025-09-01 17:00"),
    ]
    overlaps = find_overlaps("2025-09-01 11:00", "2025-09-01 14:00", records)
    assert len(overlaps) == 3
    assert find_overlaps("2025-09-01 17:00", "2025-09-01 20:00", records) == []
