# tests/test_rest_calc.py - 휴식시간 계산(기능03, 04, 05) 테스트
# DB 없이 rest_calc.py의 순수 함수만 손으로 만든 작은 사례로 검사한다.
import os
import sys
from datetime import datetime, timedelta

# 프로젝트 폴더(rest_calc.py가 있는 곳)를 import 경로에 추가한다
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rest_calc import (  # noqa: E402
    FAIL, HOURS_7D, LACK, MIN_REST_7D, NA, OK, check_24h, check_7d,
    check_moving_windows, check_rest_rules, combine_judgements, evaluate_day,
    extract_rest_periods, records_to_slots, text_to_slot,
)


# ---------- 도우미 함수 ----------

def rec(record_type, start_dt, end_dt):
    """기록 하나를 딕셔너리로 만든다. (DB 행 대신 사용)"""
    return {"record_type": record_type, "start_dt": start_dt, "end_dt": end_dt}


def daily_records(first_date, days, pattern, special=None):
    """first_date부터 days일 동안 매일 같은 일정(pattern)으로 기록을 만든다.

    pattern: [(시작 'HH:MM', 종료 'HH:MM', 'WORK'/'REST'), ...]  (종료 '24:00' 허용)
    special: {날짜: 일정} - 특정 날짜만 다른 일정을 쓸 때 (빈 목록이면 그날은 미기록)
    """
    special = special or {}
    records = []
    day = datetime.strptime(first_date, "%Y-%m-%d")
    for _ in range(days):
        date_text = day.strftime("%Y-%m-%d")
        for start, end, record_type in special.get(date_text, pattern):
            start_dt = f"{date_text} {start}"
            if end == "24:00":
                end_dt = (day + timedelta(days=1)).strftime("%Y-%m-%d 00:00")
            else:
                end_dt = f"{date_text} {end}"
            records.append(rec(record_type, start_dt, end_dt))
        day += timedelta(days=1)
    return records


# ---------- 칸 딕셔너리 ----------

def test_slots_skip_unrecorded():
    slots = records_to_slots([rec("WORK", "2025-09-01 08:00", "2025-09-01 09:00")])
    first = text_to_slot("2025-09-01 08:00")
    assert slots == {first: "WORK", first + 1: "WORK"}  # 08:00, 08:30 두 칸만


def test_slots_cross_midnight():
    slots = records_to_slots([rec("REST", "2025-09-01 22:00", "2025-09-02 06:00")])
    assert len(slots) == 16  # 8시간 = 16칸
    assert slots[text_to_slot("2025-09-01 23:30")] == "REST"
    assert slots[text_to_slot("2025-09-02 05:30")] == "REST"
    assert text_to_slot("2025-09-02 06:00") not in slots


# ---------- 24시간 기준 ----------

def test_24h_work12_rest12_ok():
    # 매일 휴식 12시간 + 근무 12시간, 검사 구간 전체가 기록됨
    pattern = [("00:00", "12:00", "REST"), ("12:00", "24:00", "WORK")]
    slots = records_to_slots(daily_records("2025-09-01", 3, pattern))
    result = check_24h(slots, "2025-09-02")
    assert result["judgement"] == OK
    assert result["rest"] == 12
    assert result["unrecorded"] == 0
    assert result["shortage"] == 0


def test_24h_rest_across_midnight():
    # 20:00 ~ 다음 날 06:00 휴식(10시간)이 자정을 넘겨도 하나로 계산된다
    records = [rec("REST", "2025-08-31 20:00", "2025-09-01 06:00")]
    records += daily_records("2025-09-01", 2, [("06:00", "20:00", "WORK")])
    records += [rec("REST", "2025-09-01 20:00", "2025-09-02 06:00"),
                rec("REST", "2025-09-02 20:00", "2025-09-03 06:00")]
    slots = records_to_slots(records)
    result = check_24h(slots, "2025-09-02")
    assert result["judgement"] == OK
    assert result["rest"] == 10  # 자정 넘김 휴식이 빠지면 10시간이 안 된다


def test_24h_rest9_work15_fail():
    pattern = [("00:00", "09:00", "REST"), ("09:00", "24:00", "WORK")]
    slots = records_to_slots(daily_records("2025-09-01", 3, pattern))
    result = check_24h(slots, "2025-09-02")
    assert result["judgement"] == FAIL
    assert result["rest"] == 9
    assert result["shortage"] == 1


def test_24h_no_records_lack():
    # 9/1만 기록이 있고 9/5는 기록이 전혀 없다 → 미기록을 휴식으로 세지 않는다
    pattern = [("00:00", "12:00", "REST"), ("12:00", "24:00", "WORK")]
    slots = records_to_slots(daily_records("2025-09-01", 1, pattern))
    result = check_24h(slots, "2025-09-05")
    assert result["judgement"] == LACK
    assert result["rest"] == 0
    assert result["unrecorded"] == 24


def test_24h_unrecorded_but_rest_enough_ok():
    # 매일 20:00~24:00 미기록이지만 기록된 휴식만 11시간
    pattern = [("00:00", "11:00", "REST"), ("11:00", "20:00", "WORK")]
    slots = records_to_slots(daily_records("2025-09-01", 3, pattern))
    result = check_24h(slots, "2025-09-02")
    assert result["judgement"] == OK
    assert result["rest"] == 11


def test_24h_unrecorded_still_short_fail():
    # 매일 휴식 6시간 + 미기록 2시간 → 미기록을 모두 휴식으로 쳐도 8시간
    pattern = [("00:00", "06:00", "REST"), ("06:00", "22:00", "WORK")]
    slots = records_to_slots(daily_records("2025-09-01", 3, pattern))
    result = check_24h(slots, "2025-09-02")
    assert result["judgement"] == FAIL
    assert result["rest"] == 6
    assert result["unrecorded"] == 2
    assert result["shortage"] == 4


# ---------- 7일 기준 ----------

# 매일 휴식 11시간 → 어떤 168시간 구간이든 휴식 77시간
PATTERN_11H = [("00:00", "11:00", "REST"), ("11:00", "24:00", "WORK")]


def test_7d_exactly_77_ok():
    slots = records_to_slots(daily_records("2025-09-01", 15, PATTERN_11H))
    result = check_7d(slots, "2025-09-10")
    assert result["judgement"] == OK
    assert result["rest"] == 77
    assert result["unrecorded"] == 0


def test_7d_76_5_fail():
    # 9/8 하루만 휴식 10.5시간 → 9/10을 검사하는 모든 168시간 구간이 76.5시간
    short_day = [("00:00", "10:30", "REST"), ("10:30", "24:00", "WORK")]
    records = daily_records("2025-09-01", 15, PATTERN_11H, {"2025-09-08": short_day})
    result = check_7d(records_to_slots(records), "2025-09-10")
    assert result["judgement"] == FAIL
    assert result["rest"] == 76.5
    assert result["shortage"] == 0.5


def test_7d_unrecorded_lack():
    # 9/8 하루 전체 미기록 → 기록된 휴식 66시간 < 77, 미기록 포함 90시간 ≥ 77
    records = daily_records("2025-09-01", 15, PATTERN_11H, {"2025-09-08": []})
    result = check_7d(records_to_slots(records), "2025-09-10")
    assert result["judgement"] == LACK
    assert result["rest"] == 66
    assert result["unrecorded"] == 24


def test_7d_fixed_window_range():
    # 9/10의 7일 구간은 9/4 00:00 이상 ~ 9/11 00:00 미만 (336칸)
    slots = records_to_slots(daily_records("2025-09-01", 15, PATTERN_11H))
    result = check_7d(slots, "2025-09-10")
    assert result["window_start"] == "2025-09-04 00:00"
    assert result["window_end"] == "2025-09-11 00:00"


def test_7d_fixed_window_differs_from_moving_min():
    # 9/3은 하루 종일 근무(휴식 0시간). 9/10의 고정 구간(9/4~9/10)에는 9/3이 들어가지 않는다.
    all_work = [("00:00", "24:00", "WORK")]
    records = daily_records("2025-09-01", 15, PATTERN_11H, {"2025-09-03": all_work})
    slots = records_to_slots(records)

    fixed = check_7d(slots, "2025-09-10")
    assert fixed["judgement"] == OK
    assert fixed["rest"] == 77  # 9/4~9/10, 매일 11시간 x 7일

    # 비교: 30분씩 이동하는 168시간 구간 48개 방식이었다면
    # 첫 구간(9/3 00:30 ~ 9/10 00:30)에 9/3 근무가 들어가 66.5시간 → 미충족
    moving = check_moving_windows(slots, "2025-09-10", HOURS_7D, MIN_REST_7D)
    assert moving["judgement"] == FAIL
    assert moving["rest"] == 66.5


# ---------- 휴식 구간 규칙 (기능05) ----------

# 김항해 패턴: 4시간 근무 - 8시간 휴식 당직 (휴식 구간 2개, 각 8시간)
PATTERN_4_8 = [("00:00", "04:00", "WORK"), ("04:00", "12:00", "REST"),
               ("12:00", "16:00", "WORK"), ("16:00", "24:00", "REST")]


def rules_for(pattern, date_text="2025-09-02", days=3, special=None):
    """9/1부터 days일 동안 pattern으로 기록을 만들고 date_text의 휴식 구간 규칙을 검사한다."""
    records = daily_records("2025-09-01", days, pattern, special)
    return check_rest_rules(records_to_slots(records), date_text)


def test_two_rest_periods_ok():
    pattern = [("00:00", "02:00", "WORK"), ("02:00", "10:00", "REST"),
               ("10:00", "14:00", "WORK"), ("14:00", "18:00", "REST"),
               ("18:00", "24:00", "WORK")]
    result = rules_for(pattern)
    assert result["count"] == 2
    assert result["count_judgement"] == OK


def test_three_rest_periods_fail():
    pattern = [("00:00", "02:00", "WORK"), ("02:00", "08:00", "REST"),
               ("08:00", "12:00", "WORK"), ("12:00", "14:00", "REST"),
               ("14:00", "18:00", "WORK"), ("18:00", "20:00", "REST"),
               ("20:00", "24:00", "WORK")]
    result = rules_for(pattern)
    assert result["count"] == 3
    assert result["count_judgement"] == FAIL


def test_rest_5_plus_5_longest_fail():
    pattern = [("00:00", "02:00", "WORK"), ("02:00", "07:00", "REST"),
               ("07:00", "12:00", "WORK"), ("12:00", "17:00", "REST"),
               ("17:00", "24:00", "WORK")]
    result = rules_for(pattern)
    assert result["longest"] == 5
    assert result["longest_judgement"] == FAIL


def test_rest_6_plus_4_longest_ok():
    pattern = [("00:00", "02:00", "WORK"), ("02:00", "08:00", "REST"),
               ("08:00", "12:00", "WORK"), ("12:00", "16:00", "REST"),
               ("16:00", "24:00", "WORK")]
    result = rules_for(pattern)
    assert result["longest"] == 6
    assert result["longest_judgement"] == OK


def test_rest_period_across_midnight_is_one():
    # 22:00 ~ 다음 날 06:00 휴식 → 하나의 구간(8시간)
    records = [rec("WORK", "2025-09-01 20:00", "2025-09-01 22:00"),
               rec("REST", "2025-09-01 22:00", "2025-09-02 06:00"),
               rec("WORK", "2025-09-02 06:00", "2025-09-02 08:00")]
    periods = extract_rest_periods(records_to_slots(records))
    assert len(periods) == 1
    assert periods[0]["start"] == "2025-09-01 22:00"
    assert periods[0]["end"] == "2025-09-02 06:00"
    assert periods[0]["hours"] == 8
    assert periods[0]["uncertain"] is False


def test_midnight_rest_belongs_to_start_date():
    # 매일 22:00~익일 06:00 휴식 → 9/2에 귀속되는 구간은 9/2 22:00 시작 구간 하나(8시간)
    pattern = [("00:00", "06:00", "REST"), ("06:00", "22:00", "WORK"),
               ("22:00", "24:00", "REST")]
    result = rules_for(pattern)
    assert result["count"] == 1
    assert result["longest"] == 8
    assert result["periods"][0]["start"] == "2025-09-02 22:00"


def test_rest_period_uncertain_when_next_unrecorded():
    records = [rec("WORK", "2025-09-01 08:00", "2025-09-01 16:00"),
               rec("REST", "2025-09-01 16:00", "2025-09-02 00:00")]
    periods = extract_rest_periods(records_to_slots(records))
    assert periods[0]["uncertain"] is True  # 뒤 칸이 미기록 → 길이 미확정


def test_gap_14h_ok():
    # 매일 00:00~10:00 휴식 → 10:00부터 다음 날 00:00까지 간격 14시간
    pattern = [("00:00", "10:00", "REST"), ("10:00", "24:00", "WORK")]
    result = rules_for(pattern)
    assert result["max_gap"] == 14
    assert result["gap_judgement"] == OK


def test_gap_14_5h_fail():
    pattern = [("00:00", "09:30", "REST"), ("09:30", "24:00", "WORK")]
    result = rules_for(pattern)
    assert result["max_gap"] == 14.5
    assert result["gap_judgement"] == FAIL


def test_gap_not_applicable_without_next_rest():
    # 9/2 휴식 뒤로 근무만 있고 다음 휴식 구간이 없다 → 간격 검사 '해당 없음'
    pattern = [("00:00", "12:00", "REST"), ("12:00", "24:00", "WORK")]
    special = {"2025-09-03": [("00:00", "24:00", "WORK")]}
    result = rules_for(pattern, special=special)
    assert result["max_gap"] is None
    assert result["gap_judgement"] == NA


def test_unrecorded_in_day_all_lack():
    # 9/2는 14:00 이후 미기록
    partial = [("00:00", "02:00", "WORK"), ("02:00", "10:00", "REST"),
               ("10:00", "14:00", "WORK")]
    result = rules_for(PATTERN_4_8, special={"2025-09-02": partial})
    assert result["count_judgement"] == LACK
    assert result["longest_judgement"] == LACK
    assert result["gap_judgement"] == LACK


def test_watch_4_8_all_ok():
    # 김항해 패턴 10일, 9/9를 평가 → 모든 항목 충족
    slots = records_to_slots(daily_records("2025-09-01", 10, PATTERN_4_8))
    result = evaluate_day(slots, "2025-09-09")
    rules = result["rest_rules"]
    assert result["check_24h"]["judgement"] == OK
    assert result["check_7d"]["judgement"] == OK
    assert rules["count"] == 2 and rules["count_judgement"] == OK
    assert rules["longest"] == 8 and rules["longest_judgement"] == OK
    assert rules["max_gap"] == 4 and rules["gap_judgement"] == OK
    assert result["judgement"] == OK
    assert result["reasons"] == []


# ---------- 일자 종합 판정 우선순위 ----------

def test_combine_priority():
    assert combine_judgements([OK, LACK, FAIL]) == FAIL
    assert combine_judgements([OK, LACK, OK]) == LACK
    assert combine_judgements([OK, OK, NA]) == OK


def test_evaluate_fail_beats_lack():
    # 매일 휴식 9시간: 9/2는 24시간 미충족, 7일은 9/1 이전 미기록 때문에 기록 부족
    pattern = [("00:00", "09:00", "REST"), ("09:00", "24:00", "WORK")]
    slots = records_to_slots(daily_records("2025-09-01", 3, pattern))
    result = evaluate_day(slots, "2025-09-02")
    assert result["check_24h"]["judgement"] == FAIL
    assert result["check_7d"]["judgement"] == LACK
    assert result["judgement"] == FAIL
    assert "24시간 기준 휴식 9시간으로 1시간 부족" in result["reasons"]


def test_evaluate_lack_beats_ok():
    # 김항해 패턴 9/2: 7일 구간에 9/1 이전 미기록 → 기록 부족, 나머지는 충족
    slots = records_to_slots(daily_records("2025-09-01", 3, PATTERN_4_8))
    result = evaluate_day(slots, "2025-09-02")
    assert result["check_7d"]["judgement"] == LACK
    assert result["check_24h"]["judgement"] == OK
    assert result["rest_rules"]["count_judgement"] == OK
    assert result["judgement"] == LACK
    assert len(result["reasons"]) == 1
