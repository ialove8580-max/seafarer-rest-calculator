# validation.py - 입력값 검증을 담당하는 파일
# (DB나 Flask를 쓰지 않고, 값만 보고 검사한다)
from datetime import datetime, timedelta

# 직책 선택 목록 (화면의 선택 상자와 검증에 함께 쓴다)
RANKS = [
    "선장", "1항사", "2항사", "3항사", "갑판장", "갑판원",
    "기관장", "1기사", "2기사", "3기사", "조기장", "기관부원", "조리장",
]

# 선박명, 선원 이름의 최대 글자 수
MAX_NAME_LENGTH = 50


def clean_crew_form(form):
    """폼에서 선원 정보를 꺼내 앞뒤 공백을 지운 딕셔너리로 돌려준다."""
    return {
        "vessel_name": form.get("vessel_name", "").strip(),
        "name": form.get("name", "").strip(),
        "rank": form.get("rank", "").strip(),
    }


def validate_crew(data):
    """선원 정보를 검사해서 오류 문구 목록을 돌려준다. (오류가 없으면 빈 목록)"""
    errors = []

    # 선박명 검사
    if data["vessel_name"] == "":
        errors.append("선박명을 입력해 주세요.")
    elif len(data["vessel_name"]) > MAX_NAME_LENGTH:
        errors.append(f"선박명은 {MAX_NAME_LENGTH}자 이하로 입력해 주세요.")

    # 선원 이름 검사
    if data["name"] == "":
        errors.append("선원 이름을 입력해 주세요.")
    elif len(data["name"]) > MAX_NAME_LENGTH:
        errors.append(f"선원 이름은 {MAX_NAME_LENGTH}자 이하로 입력해 주세요.")

    # 직책 검사
    if data["rank"] == "":
        errors.append("직책을 선택해 주세요.")
    elif data["rank"] not in RANKS:
        errors.append("직책은 목록에 있는 값만 선택할 수 있습니다.")

    return errors


# ---------------------------------------------------------------
# 근무·휴식 기록 검증 (기능02)
# ---------------------------------------------------------------
# 기록 구분: DB에 저장하는 값 → 화면에 보여 줄 한글 이름
RECORD_TYPES = {"WORK": "근무", "REST": "휴식"}

# 모든 기록은 30분 단위
SLOT_MINUTES = 30

# 날짜·시각 형식 (DB에는 'YYYY-MM-DD HH:MM' 문자열로 저장)
DATE_FORMAT = "%Y-%m-%d"
TIME_FORMAT = "%H:%M"
DATETIME_FORMAT = "%Y-%m-%d %H:%M"

SAME_TIME_ERROR = "시작과 종료 시각이 같습니다. 24시간 연속 기록은 나누어 입력하세요."


def clean_record_form(form):
    """폼에서 기록 입력값을 꺼내 앞뒤 공백을 지운 딕셔너리로 돌려준다."""
    return {
        "crew_id": form.get("crew_id", "").strip(),
        "record_type": form.get("record_type", "").strip(),
        "start_date": form.get("start_date", "").strip(),
        "start_time": form.get("start_time", "").strip(),
        "end_time": form.get("end_time", "").strip(),
    }


def parse_date(text):
    """'YYYY-MM-DD' 문자열을 날짜로 바꾼다. 형식이 틀리면 None."""
    try:
        return datetime.strptime(text, DATE_FORMAT)
    except ValueError:
        return None


def parse_time(text):
    """'HH:MM' 문자열을 시각으로 바꾼다. 형식이 틀리면 None."""
    try:
        return datetime.strptime(text, TIME_FORMAT)
    except ValueError:
        return None


def check_time(text, label):
    """시각 하나를 검사해서 오류 문구를 돌려준다. (문제없으면 None)"""
    if text == "":
        return f"{label}을 입력해 주세요."
    t = parse_time(text)
    if t is None:
        return f"{label} 형식이 올바르지 않습니다. (예: 08:30)"
    if t.minute % SLOT_MINUTES != 0:
        return f"{label}은 30분 단위(00분 또는 30분)로만 입력할 수 있습니다."
    return None


def validate_record(data):
    """기록 입력값을 검사해서 오류 문구 목록을 돌려준다. (DB 없이 값만 검사)
    겹침 검사는 기존 기록이 필요하므로 find_overlaps()에서 따로 한다."""
    errors = []

    # 선원 검사 (실제로 있는 선원인지는 app.py에서 DB로 확인)
    if data["crew_id"] == "":
        errors.append("선원을 선택해 주세요.")
    elif not data["crew_id"].isdigit():
        errors.append("선원 선택 값이 올바르지 않습니다.")

    # 구분 검사
    if data["record_type"] == "":
        errors.append("구분(근무/휴식)을 선택해 주세요.")
    elif data["record_type"] not in RECORD_TYPES:
        errors.append("구분은 근무 또는 휴식만 선택할 수 있습니다.")

    # 시작 날짜 검사
    if data["start_date"] == "":
        errors.append("시작 날짜를 입력해 주세요.")
    elif parse_date(data["start_date"]) is None:
        errors.append("시작 날짜 형식이 올바르지 않습니다. (예: 2025-09-01)")

    # 시작·종료 시각 검사
    start_error = check_time(data["start_time"], "시작 시각")
    end_error = check_time(data["end_time"], "종료 시각")
    if start_error:
        errors.append(start_error)
    if end_error:
        errors.append(end_error)

    # 두 시각이 모두 올바를 때만 '같은 시각인지' 비교한다
    if not start_error and not end_error:
        if parse_time(data["start_time"]) == parse_time(data["end_time"]):
            errors.append(SAME_TIME_ERROR)

    return errors


def build_record_period(start_date, start_time, end_time):
    """'시작 날짜 + 시작 시각 + 종료 시각'을 (시작일시, 종료일시) 문자열로 바꾼다.
    종료 시각이 시작 시각보다 이르면 종료는 다음 날로 본다.
    (validate_record()를 통과한 값만 넣어야 한다)

    예) ('2025-09-01', '22:00', '06:00') → ('2025-09-01 22:00', '2025-09-02 06:00')
    """
    start = datetime.strptime(f"{start_date} {start_time}", DATETIME_FORMAT)
    end = datetime.strptime(f"{start_date} {end_time}", DATETIME_FORMAT)
    if end < start:
        end = end + timedelta(days=1)  # 자정을 넘김 → 다음 날
    return start.strftime(DATETIME_FORMAT), end.strftime(DATETIME_FORMAT)


def record_hours(start_dt, end_dt):
    """기록의 길이를 시간 단위로 돌려준다. 예) 22:00~다음 날 06:00 → 8.0"""
    start = datetime.strptime(start_dt, DATETIME_FORMAT)
    end = datetime.strptime(end_dt, DATETIME_FORMAT)
    return (end - start).total_seconds() / 3600


def is_next_day(start_dt, end_dt):
    """종료일시가 시작일시와 다른 날짜(다음 날)이면 True."""
    return start_dt[:10] != end_dt[:10]


def find_overlaps(start_dt, end_dt, records):
    """새 기록(start_dt ~ end_dt)과 시간이 겹치는 기존 기록 목록을 돌려준다.
    records: start_dt, end_dt 값을 가진 기록들 (딕셔너리 또는 DB 행)

    - 두 기록이 겹친다 = (새 시작 < 기존 종료) 그리고 (기존 시작 < 새 종료)
    - 맞닿는 경우(기존 종료 = 새 시작)는 '<' 조건에 걸리지 않으므로 허용된다.
    - 'YYYY-MM-DD HH:MM' 문자열은 자릿수가 고정이라 글자 비교로도 시간 순서가 맞다.
    """
    overlaps = []
    for r in records:
        if start_dt < r["end_dt"] and r["start_dt"] < end_dt:
            overlaps.append(r)
    return overlaps


def overlap_errors(overlaps):
    """겹치는 기록마다 '어떤 기록과 겹치는지' 알려 주는 오류 문구를 만든다."""
    errors = []
    for r in overlaps:
        type_name = RECORD_TYPES.get(r["record_type"], r["record_type"])
        errors.append(
            f"기존 기록과 시간이 겹칩니다: {type_name} {r['start_dt']} ~ {r['end_dt']}"
        )
    return errors
