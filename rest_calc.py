# rest_calc.py - 휴식시간 계산 모듈
#   (기능03: 24시간 기준, 기능04: 7일 기준, 기능05: 휴식 구간 규칙과 일자 종합 평가)
#
# Flask나 DB에 의존하지 않는 순수 파이썬 함수만 모아 둔다.
# (콘솔 데모를 실행할 때만 db.py를 불러온다)
#
# 실행 방법:  python rest_calc.py
#   → DB에 있는 선원별로 일자별 24시간·7일·휴식 구간 규칙·종합 판정 표를 출력한다.
#
# 계산 방식 (30분 칸 방식)
#   1) 시간을 30분 단위 '칸'으로 나누고, 칸마다 번호를 붙인다.
#      칸 번호 = (기준 시각 2000-01-01 00:00부터 지난 분) ÷ 30
#   2) 기록을 칸 딕셔너리 {칸 번호: 'WORK' 또는 'REST'}로 바꾼다.
#      기록이 없는 칸은 딕셔너리에 없다 → '미기록'
#   3) 검사할 구간(24시간 = 48칸, 7일 = 336칸)의 칸을 하나씩 세어
#      (24시간은 30분씩 이동하는 구간 48개, 7일은 D-6일~D일 고정 구간 1개)
#      휴식 칸 수(r)와 미기록 칸 수(u)를 구해 판정한다.
#   4) 연속된 휴식 칸을 '휴식 구간'으로 합쳐 분할 횟수·최장 휴식·간격을 검사한다.
from datetime import datetime, timedelta

# ---------------------------------------------------------------
# 기준값 (판정에 쓰는 숫자는 모두 여기에 모은다)
# ---------------------------------------------------------------
MIN_REST_24H = 10      # 24시간 동안 최소 휴식 10시간
MIN_REST_7D = 77       # 7일(168시간) 동안 최소 휴식 77시간
HOURS_24H = 24         # 24시간 구간의 길이(시간)
HOURS_7D = 168         # 7일 구간의 길이(시간)
# 휴식 구간 규칙(4-3)
MIN_LONGEST_REST = 6   # 가장 긴 휴식 구간 6시간 이상
MAX_REST_GAP = 14      # 휴식 구간 사이 간격 14시간 이하
MAX_REST_PERIODS = 2   # 하루 휴식 구간 2개 이하

# ---------------------------------------------------------------
# 시간·칸 관련 값
# ---------------------------------------------------------------
SLOT_MINUTES = 30                       # 칸 하나 = 30분
SLOTS_PER_HOUR = 60 // SLOT_MINUTES     # 1시간 = 2칸
SLOTS_PER_DAY = 24 * SLOTS_PER_HOUR     # 하루 = 48칸
BASE_TIME = datetime(2000, 1, 1)        # 칸 번호 0번이 시작하는 시각
DATETIME_FORMAT = "%Y-%m-%d %H:%M"
DATE_FORMAT = "%Y-%m-%d"

WORK = "WORK"  # 근무
REST = "REST"  # 휴식

# 판정 결과 문구
OK = "충족"
FAIL = "미충족"
LACK = "기록 부족"
NA = "해당 없음"   # 검사할 대상이 없을 때 (휴식 사이 간격)


# ---------------------------------------------------------------
# 1. 시각 ↔ 칸 번호 변환
# ---------------------------------------------------------------
def datetime_to_slot(dt):
    """datetime을 칸 번호로 바꾼다. (그 시각에 '시작하는' 칸의 번호)"""
    minutes = int((dt - BASE_TIME).total_seconds() // 60)
    return minutes // SLOT_MINUTES


def text_to_slot(text):
    """'YYYY-MM-DD HH:MM' 문자열을 칸 번호로 바꾼다."""
    return datetime_to_slot(datetime.strptime(text, DATETIME_FORMAT))


def slot_to_text(slot):
    """칸 번호를 그 칸이 시작하는 시각 문자열로 바꾼다."""
    dt = BASE_TIME + timedelta(minutes=slot * SLOT_MINUTES)
    return dt.strftime(DATETIME_FORMAT)


def date_to_slot(date_text):
    """'YYYY-MM-DD' 날짜의 00:00 칸 번호를 돌려준다."""
    return text_to_slot(date_text + " 00:00")


def slots_to_hours(count):
    """칸 개수를 시간으로 바꾼다. 예: 21칸 → 10.5"""
    return count / SLOTS_PER_HOUR


def format_hours(hours):
    """시간 숫자를 보기 좋게 바꾼다. 예: 10.0 → '10', 10.5 → '10.5'"""
    return f"{hours:g}"


# ---------------------------------------------------------------
# 2. 기록 목록 → 칸 딕셔너리
# ---------------------------------------------------------------
def records_to_slots(records):
    """기록 목록을 {칸 번호: 'WORK' 또는 'REST'} 딕셔너리로 바꾼다.

    records의 각 항목은 record_type, start_dt, end_dt 값을 가진다.
    (DB 행이나 딕셔너리 모두 사용 가능)
    종료일시가 다음 날이어도 칸 번호가 계속 이어지므로 자정 넘김이 자연스럽게 처리된다.
    기록이 없는 칸은 넣지 않는다 → 미기록.
    """
    slots = {}
    for record in records:
        start = text_to_slot(record["start_dt"])
        end = text_to_slot(record["end_dt"])
        # 종료 칸은 포함하지 않는다 (08:00~09:00 이면 08:00, 08:30 두 칸)
        for slot in range(start, end):
            slots[slot] = record["record_type"]
    return slots


# ---------------------------------------------------------------
# 3. 공통: 한 구간 세기와 판정
# ---------------------------------------------------------------
def count_window(slots, first_slot, last_slot):
    """first_slot부터 last_slot 직전까지 휴식 칸 수와 미기록 칸 수를 센다."""
    rest = 0
    unrecorded = 0
    for slot in range(first_slot, last_slot):
        value = slots.get(slot)  # 없으면 None = 미기록
        if value == REST:
            rest += 1
        elif value is None:
            unrecorded += 1
    return rest, unrecorded


def judge_window(rest_hours, unrecorded_hours, standard):
    """한 구간 판정 (CLAUDE.md '공통: 구간 판정 방식')"""
    if rest_hours >= standard:
        return OK
    if rest_hours + unrecorded_hours < standard:
        return FAIL  # 미기록을 모두 휴식으로 쳐도 모자람
    return LACK


def combine_judgements(judgements):
    """여러 판정을 묶는다. 미충족 > 기록 부족 > 충족 순으로 우선한다."""
    if FAIL in judgements:
        return FAIL
    if LACK in judgements:
        return LACK
    return OK


def check_moving_windows(slots, date_text, window_hours, standard):
    """날짜 D에 대해 D 00:30 ~ D+1 00:00에 '끝나는' 구간 48개를 검사한다. (24시간 판정에 사용)

    구간 길이는 window_hours 시간, 기준은 standard 시간.
    48개 구간 중 휴식이 가장 적은 구간의 정보를 결과로 돌려준다.
    """
    window_slots = window_hours * SLOTS_PER_HOUR
    day_start = date_to_slot(date_text)

    judgements = []
    min_info = None  # 휴식이 가장 적은 구간 정보
    for k in range(1, SLOTS_PER_DAY + 1):
        end = day_start + k            # 구간이 끝나는 칸 번호 (이 칸은 포함 안 함)
        start = end - window_slots     # 구간이 시작하는 칸 번호
        rest, unrecorded = count_window(slots, start, end)
        rest_h = slots_to_hours(rest)
        unrec_h = slots_to_hours(unrecorded)
        judgements.append(judge_window(rest_h, unrec_h, standard))
        if min_info is None or rest_h < min_info["rest"]:
            min_info = {"rest": rest_h, "unrecorded": unrec_h,
                        "start": slot_to_text(start), "end": slot_to_text(end)}

    result = combine_judgements(judgements)
    shortage = max(0, standard - min_info["rest"])
    return {
        "judgement": result,
        "rest": min_info["rest"],             # 48개 구간 중 최소 휴식시간
        "unrecorded": min_info["unrecorded"], # 그 구간의 미기록시간
        "shortage": shortage,                 # 기준까지 부족한 시간
        "window_start": min_info["start"],
        "window_end": min_info["end"],
        "message": make_message(result, min_info, standard, shortage),
    }


def make_message(result, min_info, standard, shortage):
    """판정 결과를 설명하는 한글 문구를 만든다."""
    rest = format_hours(min_info["rest"])
    period = f"{min_info['start']} ~ {min_info['end']}"
    if result == OK:
        return f"모든 구간에서 휴식 {standard}시간 이상입니다. (최소 {rest}시간, {period})"
    if result == FAIL:
        return (f"휴식이 기준 {standard}시간보다 {format_hours(shortage)}시간 부족한 "
                f"구간이 있습니다. (최소 {rest}시간, {period})")
    return (f"미기록 시간이 있어 기준 충족 여부를 확정할 수 없는 구간이 있습니다. "
            f"(최소 휴식 {rest}시간, 미기록 {format_hours(min_info['unrecorded'])}시간, {period})")


# ---------------------------------------------------------------
# 4. 24시간 판정 (기능03)과 7일 판정 (기능04)
# ---------------------------------------------------------------
def check_24h(slots, date_text):
    """24시간 기준(최소 휴식 10시간) 판정.

    결과: judgement(판정), rest(최소 휴식시간), unrecorded(그때의 미기록시간),
          shortage(부족 시간), message(설명) 등
    """
    return check_moving_windows(slots, date_text, HOURS_24H, MIN_REST_24H)


def check_7d(slots, date_text):
    """7일 기준(최소 휴식 77시간) 판정.

    날짜 D에 대해 고정 구간 하나만 검사한다:
    D-6일 00:00 이상 ~ D+1일 00:00 미만 (168시간 = 30분 칸 336개)
    결과: judgement(판정), rest(이 구간의 휴식 합계), unrecorded(미기록시간),
          shortage(부족 시간), message(설명) 등
    """
    end = date_to_slot(date_text) + SLOTS_PER_DAY    # D+1일 00:00 (포함 안 함)
    start = end - HOURS_7D * SLOTS_PER_HOUR          # D-6일 00:00
    rest, unrecorded = count_window(slots, start, end)
    info = {"rest": slots_to_hours(rest), "unrecorded": slots_to_hours(unrecorded),
            "start": slot_to_text(start), "end": slot_to_text(end)}

    result = judge_window(info["rest"], info["unrecorded"], MIN_REST_7D)
    shortage = max(0, MIN_REST_7D - info["rest"])
    return {
        "judgement": result,
        "rest": info["rest"],               # 7일 구간의 휴식 합계
        "unrecorded": info["unrecorded"],   # 7일 구간의 미기록시간
        "shortage": shortage,
        "window_start": info["start"],
        "window_end": info["end"],
        "message": make_7d_message(result, info, shortage),
    }


def make_7d_message(result, info, shortage):
    """7일 판정 결과를 설명하는 한글 문구를 만든다."""
    rest = format_hours(info["rest"])
    period = f"{info['start']} ~ {info['end']}"
    if result == OK:
        return f"7일 휴식 합계 {rest}시간으로 기준 {MIN_REST_7D}시간 이상입니다. ({period})"
    if result == FAIL:
        return (f"7일 휴식 합계 {rest}시간으로 기준보다 "
                f"{format_hours(shortage)}시간 부족합니다. ({period})")
    return (f"7일 휴식 합계 {rest}시간, 미기록 {format_hours(info['unrecorded'])}시간이 있어 "
            f"기준 충족 여부를 확정할 수 없습니다. ({period})")


# ---------------------------------------------------------------
# 5. 휴식 구간 규칙 (기능05: CLAUDE.md 4-3의 a, b, c)
# ---------------------------------------------------------------
def extract_rest_periods(slots):
    """연속된 휴식 칸을 하나의 '휴식 구간'으로 합친다. (자정을 넘겨도 하나)

    돌려주는 목록의 각 항목(딕셔너리):
      start_slot, end_slot : 시작 칸 번호, 종료 칸 번호(종료 칸은 포함 안 함)
      start, end           : 시작·종료 시각 문자열 'YYYY-MM-DD HH:MM'
      hours                : 길이(시간)
      uncertain            : 바로 앞 칸이나 뒤 칸이 미기록이면 True (길이 미확정)
    """
    rest_slots = sorted(slot for slot, value in slots.items() if value == REST)
    periods = []
    for slot in rest_slots:
        if periods and periods[-1]["end_slot"] == slot:
            periods[-1]["end_slot"] = slot + 1   # 앞 구간에 바로 이어짐 → 늘린다
        else:
            periods.append({"start_slot": slot, "end_slot": slot + 1})

    for period in periods:
        start, end = period["start_slot"], period["end_slot"]
        period["start"] = slot_to_text(start)
        period["end"] = slot_to_text(end)
        period["hours"] = slots_to_hours(end - start)
        period["uncertain"] = slots.get(start - 1) is None or slots.get(end) is None
    return periods


def has_unrecorded(slots, first_slot, last_slot):
    """first_slot부터 last_slot 직전까지 미기록 칸이 하나라도 있으면 True"""
    _, unrecorded = count_window(slots, first_slot, last_slot)
    return unrecorded > 0


def check_gaps(slots, periods, day_start, day_end):
    """휴식 구간 사이 간격 검사 (c). 간격은 '앞 휴식 종료 시각'이 속한 날짜에 귀속한다.

    결과: (최대 간격 시간, 판정)  - 검사할 간격이 없으면 (None, '해당 없음')
    """
    judgements = []
    max_gap = None
    for i in range(len(periods) - 1):   # 마지막 구간은 다음 휴식이 없으므로 제외
        end = periods[i]["end_slot"]
        if not (day_start <= end < day_end):
            continue                    # 앞 휴식 종료 시각이 이 날짜가 아님
        next_start = periods[i + 1]["start_slot"]
        gap = slots_to_hours(next_start - end)
        if has_unrecorded(slots, end, next_start):
            judgements.append(LACK)     # 간격 안에 미기록이 있음
        elif gap > MAX_REST_GAP:
            judgements.append(FAIL)
        else:
            judgements.append(OK)
        if max_gap is None or gap > max_gap:
            max_gap = gap

    if not judgements:
        return None, NA
    return max_gap, combine_judgements(judgements)


def check_rest_rules(slots, date_text):
    """일자별 휴식 구간 규칙 검사 (a 분할 횟수, b 최장 휴식, c 휴식 사이 간격)

    결과 딕셔너리:
      periods                    : 이 날짜에 귀속된(시작 시각이 이 날짜인) 휴식 구간 목록
      count, count_judgement     : 휴식 구간 개수와 판정 (2개 이하 충족)
      longest, longest_judgement : 가장 긴 휴식 구간(시간)과 판정 (6시간 이상 충족)
      max_gap, gap_judgement     : 휴식 사이 최대 간격(시간)과 판정 (14시간 이하 충족)
      lack_reason                : 세 항목이 모두 '기록 부족'일 때 그 이유 (아니면 None)
    """
    day_start = date_to_slot(date_text)
    day_end = day_start + SLOTS_PER_DAY
    all_periods = extract_rest_periods(slots)
    # 휴식 구간은 시작 시각이 속한 날짜에 귀속한다
    periods = [p for p in all_periods if day_start <= p["start_slot"] < day_end]

    count = len(periods)
    longest = max([p["hours"] for p in periods], default=0)
    max_gap, gap_judgement = check_gaps(slots, all_periods, day_start, day_end)
    result = {"periods": periods, "count": count, "longest": longest,
              "max_gap": max_gap, "lack_reason": None}

    # 하루 전체(00:00~24:00)가 기록되어 있고 휴식 구간이 모두 확정일 때만 판정한다
    _, unrecorded = count_window(slots, day_start, day_end)
    if unrecorded > 0:
        result["lack_reason"] = (f"휴식 구간 규칙: 그날 기록 없는 시간 "
                                 f"{format_hours(slots_to_hours(unrecorded))}시간 때문에 판정 불가")
    elif any(p["uncertain"] for p in periods):
        result["lack_reason"] = ("휴식 구간 규칙: 휴식 구간 앞뒤에 기록 없는 시간이 있어 "
                                 "휴식 길이가 확정되지 않아 판정 불가")
    if result["lack_reason"]:
        result["count_judgement"] = LACK
        result["longest_judgement"] = LACK
        result["gap_judgement"] = LACK
        return result

    result["count_judgement"] = OK if count <= MAX_REST_PERIODS else FAIL
    # 휴식 구간이 하나도 없으면 longest = 0 → 미충족
    result["longest_judgement"] = OK if longest >= MIN_LONGEST_REST else FAIL
    result["gap_judgement"] = gap_judgement
    return result


# ---------------------------------------------------------------
# 6. 일자 종합 평가 (24시간 + 7일 + 휴식 구간 규칙)
# ---------------------------------------------------------------
def evaluate_day(slots, date_text):
    """한 날짜의 모든 판정을 모아 종합 판정과 사유 문구 목록을 돌려준다.

    결과: date, judgement(종합 판정), check_24h, check_7d, rest_rules, reasons(사유 목록)
    종합 판정: 하나라도 미충족 → 미충족, 아니면 하나라도 기록 부족 → 기록 부족,
              모두 충족 → 충족 ('해당 없음'은 판정에 영향 없음)
    """
    r24 = check_24h(slots, date_text)
    r7 = check_7d(slots, date_text)
    rules = check_rest_rules(slots, date_text)
    judgements = [r24["judgement"], r7["judgement"], rules["count_judgement"],
                  rules["longest_judgement"], rules["gap_judgement"]]
    return {
        "date": date_text,
        "judgement": combine_judgements(judgements),
        "check_24h": r24,
        "check_7d": r7,
        "rest_rules": rules,
        "reasons": reasons_24h_7d(r24, r7) + reasons_rest_rules(rules),
    }


def reasons_24h_7d(r24, r7):
    """24시간·7일 판정이 충족이 아닐 때의 사유 문구를 만든다."""
    reasons = []
    if r24["judgement"] == FAIL:
        reasons.append(f"24시간 기준 휴식 {format_hours(r24['rest'])}시간으로 "
                       f"{format_hours(r24['shortage'])}시간 부족")
    elif r24["judgement"] == LACK:
        reasons.append(f"24시간 기준: 기록 없는 시간 {format_hours(r24['unrecorded'])}시간 "
                       f"때문에 판정 불가 (최소 휴식 {format_hours(r24['rest'])}시간)")
    if r7["judgement"] == FAIL:
        reasons.append(f"7일 기준 휴식 합계 {format_hours(r7['rest'])}시간으로 "
                       f"{format_hours(r7['shortage'])}시간 부족")
    elif r7["judgement"] == LACK:
        reasons.append(f"7일 기준: 기록 없는 시간 {format_hours(r7['unrecorded'])}시간 "
                       f"때문에 판정 불가 (휴식 합계 {format_hours(r7['rest'])}시간)")
    return reasons


def reasons_rest_rules(rules):
    """휴식 구간 규칙(a~c) 판정이 충족이 아닐 때의 사유 문구를 만든다."""
    if rules["lack_reason"]:
        return [rules["lack_reason"]]   # 세 항목 모두 기록 부족 → 한 문장으로
    reasons = []
    if rules["count_judgement"] == FAIL:
        reasons.append(f"하루 휴식 구간 {rules['count']}개로 기준 {MAX_REST_PERIODS}개 초과")
    if rules["longest_judgement"] == FAIL:
        if rules["count"] == 0:
            reasons.append(f"휴식 구간이 없어 {MIN_LONGEST_REST}시간 연속 휴식 기준 미충족")
        else:
            short = MIN_LONGEST_REST - rules["longest"]
            reasons.append(f"가장 긴 휴식 {format_hours(rules['longest'])}시간으로 "
                           f"{MIN_LONGEST_REST}시간 연속 휴식 기준에 {format_hours(short)}시간 부족")
    if rules["gap_judgement"] == FAIL:
        over = rules["max_gap"] - MAX_REST_GAP
        reasons.append(f"휴식 사이 간격 {format_hours(rules['max_gap'])}시간으로 "
                       f"기준 {MAX_REST_GAP}시간을 {format_hours(over)}시간 초과")
    elif rules["gap_judgement"] == LACK:
        reasons.append("휴식 사이 간격 안에 기록 없는 시간이 있어 간격 판정 불가")
    return reasons


# ---------------------------------------------------------------
# 6-1. 달력상 하루(00:00~24:00)의 근무·휴식·미기록 시간 (결과 화면 표시용)
# ---------------------------------------------------------------
def count_day_hours(slots, date_text):
    """그날 00:00~24:00의 근무·휴식·미기록 시간을 센다.

    결과 예: {"work": 8.0, "rest": 16.0, "unrecorded": 0.0}
    (세 값을 더하면 항상 24시간)
    """
    day_start = date_to_slot(date_text)
    rest, unrecorded = count_window(slots, day_start, day_start + SLOTS_PER_DAY)
    work = SLOTS_PER_DAY - rest - unrecorded
    return {"work": slots_to_hours(work), "rest": slots_to_hours(rest),
            "unrecorded": slots_to_hours(unrecorded)}


def make_date_list(date_from, date_to):
    """'YYYY-MM-DD' 시작일부터 종료일까지(둘 다 포함) 날짜 문자열 목록을 만든다."""
    day = datetime.strptime(date_from, DATE_FORMAT).date()
    last = datetime.strptime(date_to, DATE_FORMAT).date()
    dates = []
    while day <= last:
        dates.append(day.strftime(DATE_FORMAT))
        day += timedelta(days=1)
    return dates


# ---------------------------------------------------------------
# 7. 콘솔 데모 (python rest_calc.py)
# ---------------------------------------------------------------
def get_date_range(slots):
    """칸 딕셔너리에서 기록이 있는 첫 날짜와 마지막 날짜 목록을 만든다."""
    first = BASE_TIME + timedelta(minutes=min(slots) * SLOT_MINUTES)
    last = BASE_TIME + timedelta(minutes=max(slots) * SLOT_MINUTES)
    dates = []
    day = first.date()
    while day <= last.date():
        dates.append(day.strftime(DATE_FORMAT))
        day += timedelta(days=1)
    return dates


def print_crew_table(crew, slots):
    """선원 한 명의 일자별 판정 표를 출력한다."""
    print(f"\n■ {crew['name']} ({crew['rank']}, {crew['vessel_name']})")
    if not slots:
        print("  기록이 없습니다.")
        return
    print(f"  {'날짜':<10} | {'24h 최소휴식':>8} | {'24h 판정':<6} | {'7일 휴식합계':>8} | "
          f"{'7일 판정':<6} | 분할 횟수 | 최장 휴식 | 최대 간격 | 종합 판정")
    print("  " + "-" * 120)
    for date_text in get_date_range(slots):
        result = evaluate_day(slots, date_text)
        r24, r7, rules = result["check_24h"], result["check_7d"], result["rest_rules"]
        gap = "-" if rules["max_gap"] is None else format_hours(rules["max_gap"]) + "시간"
        print(f"  {date_text} | {format_hours(r24['rest']):>10}시간 | "
              f"{r24['judgement']:<6} | {format_hours(r7['rest']):>10}시간 | "
              f"{r7['judgement']:<6} | {rules['count']:>3}개({rules['count_judgement']}) | "
              f"{format_hours(rules['longest']):>4}시간({rules['longest_judgement']}) | "
              f"{gap:>6}({rules['gap_judgement']}) | {result['judgement']}")


def main():
    # DB는 데모에서만 사용한다 (계산 함수들은 DB와 무관)
    from db import get_all_crews, get_crew_records

    crews = get_all_crews()
    if not crews:
        print("선원이 없습니다. 먼저 python seed_data.py 로 가상 데이터를 넣어 주세요.")
        return
    print("※ 7일 휴식합계는 D-6일 00:00 ~ D+1일 00:00 고정 구간(168시간)의 휴식 합계입니다.")
    for crew in crews:
        slots = records_to_slots(get_crew_records(crew["id"]))
        print_crew_table(crew, slots)


if __name__ == "__main__":
    main()
