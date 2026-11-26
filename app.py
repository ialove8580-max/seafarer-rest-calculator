# app.py - 웹 화면(라우트)을 담당하는 파일
import socket   # 폰 접속 모드에서 PC의 IP 주소를 찾을 때 사용
import sys      # 실행할 때 붙인 옵션(--phone)을 읽을 때 사용

from flask import Flask, abort, flash, redirect, render_template, request, url_for

from db import get_connection, get_crew_records, init_db_if_needed
from rest_calc import (
    FAIL, LACK, MIN_REST_7D, MIN_REST_24H, OK, count_day_hours, evaluate_day,
    get_date_range, make_date_list,
    records_to_slots,
)
from validation import (
    RANKS, RECORD_TYPES, build_record_period, clean_crew_form, clean_record_form,
    find_overlaps, is_next_day, overlap_errors, parse_date, record_hours,
    validate_crew, validate_record,
)

app = Flask(__name__)

# flash 메시지를 쓰려면 비밀키가 필요하다. (학습용 값이므로 실제 서비스에서는 바꿔야 함)
app.secret_key = "dev-only-secret-key"


@app.route("/")
def index():
    """첫 화면"""
    return render_template("index.html")


# ---------------------------------------------------------------
# 선원 관리 (기능01)
# ---------------------------------------------------------------

# SQLite가 저장할 수 있는 가장 큰 정수. 이보다 큰 번호는 DB에 넣으면 오류가 나므로
# 미리 '없는 번호'로 처리한다. (예: 주소에 crew_id=99999999999999999999 입력)
MAX_DB_ID = 9223372036854775807


def find_crew(crew_id):
    """선원 한 명을 찾아 돌려준다. 없으면 None."""
    if crew_id > MAX_DB_ID:
        return None
    conn = get_connection()
    crew = conn.execute("SELECT * FROM crew WHERE id = ?", (crew_id,)).fetchone()
    conn.close()
    return crew


def get_crew(crew_id):
    """선원 한 명을 찾아 돌려준다. 없으면 404 화면을 보여 준다."""
    crew = find_crew(crew_id)
    if crew is None:
        abort(404)
    return crew


def get_all_crews():
    """전체 선원 목록 (선박명, 이름 순)"""
    conn = get_connection()
    crews = conn.execute("SELECT * FROM crew ORDER BY vessel_name, name").fetchall()
    conn.close()
    return crews


def is_duplicate_crew(data, exclude_id=None):
    """같은 선박명 + 같은 선원 이름이 이미 있으면 True.
    수정할 때는 자기 자신(exclude_id)은 빼고 검사한다."""
    conn = get_connection()
    row = conn.execute(
        "SELECT id FROM crew WHERE vessel_name = ? AND name = ? AND id != ?",
        (data["vessel_name"], data["name"], exclude_id or 0),
    ).fetchone()
    conn.close()
    return row is not None


def check_crew_form(data, exclude_id=None):
    """입력값 검증 + 중복 검사를 한 번에 하고 오류 목록을 돌려준다."""
    errors = validate_crew(data)
    if not errors and is_duplicate_crew(data, exclude_id):
        errors.append("같은 선박에 같은 이름의 선원이 이미 등록되어 있습니다.")
    return errors


@app.route("/crew")
def crew_list():
    """선원 목록 화면"""
    return render_template("crew_list.html", crews=get_all_crews())


@app.route("/crew/new", methods=["GET", "POST"])
def crew_new():
    """선원 등록 화면 (GET: 빈 폼, POST: 저장)"""
    data = {"vessel_name": "", "name": "", "rank": ""}
    errors = []

    if request.method == "POST":
        data = clean_crew_form(request.form)
        errors = check_crew_form(data)
        if not errors:
            conn = get_connection()
            conn.execute(
                "INSERT INTO crew (vessel_name, name, rank) VALUES (?, ?, ?)",
                (data["vessel_name"], data["name"], data["rank"]),
            )
            conn.commit()
            conn.close()
            flash(f"'{data['name']}' 선원을 등록했습니다.", "success")
            return redirect(url_for("crew_list"))

    # 처음 열었거나 오류가 있으면 폼을 다시 보여 준다 (입력값 유지)
    return render_template("crew_form.html", data=data, errors=errors,
                           ranks=RANKS, title="선원 등록")


@app.route("/crew/<int:crew_id>/edit", methods=["GET", "POST"])
def crew_edit(crew_id):
    """선원 수정 화면 (GET: 기존 값이 채워진 폼, POST: 저장)"""
    crew = get_crew(crew_id)
    data = {"vessel_name": crew["vessel_name"], "name": crew["name"], "rank": crew["rank"]}
    errors = []

    if request.method == "POST":
        data = clean_crew_form(request.form)
        errors = check_crew_form(data, exclude_id=crew_id)
        if not errors:
            conn = get_connection()
            conn.execute(
                "UPDATE crew SET vessel_name = ?, name = ?, rank = ? WHERE id = ?",
                (data["vessel_name"], data["name"], data["rank"], crew_id),
            )
            conn.commit()
            conn.close()
            flash(f"'{data['name']}' 선원 정보를 수정했습니다.", "success")
            return redirect(url_for("crew_list"))

    return render_template("crew_form.html", data=data, errors=errors,
                           ranks=RANKS, title="선원 수정")


@app.route("/crew/<int:crew_id>/delete", methods=["POST"])
def crew_delete(crew_id):
    """선원 삭제 (POST만 허용). ON DELETE CASCADE로 기록도 함께 삭제된다."""
    crew = get_crew(crew_id)
    conn = get_connection()  # 이 연결에서 외래키 검사가 켜져 있어야 CASCADE가 동작한다
    conn.execute("DELETE FROM crew WHERE id = ?", (crew_id,))
    conn.commit()
    conn.close()
    flash(f"'{crew['name']}' 선원과 근무·휴식 기록을 삭제했습니다.", "success")
    return redirect(url_for("crew_list"))


# ---------------------------------------------------------------
# 근무·휴식 기록 입력 (기능02)
# ---------------------------------------------------------------

def load_records(crew_id):
    """한 선원의 기록 전체를 시작일시 순으로 돌려준다."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT * FROM records WHERE crew_id = ? ORDER BY start_dt", (crew_id,)
    ).fetchall()
    conn.close()
    return rows


def check_record_form(data, exclude_id=None):
    """입력값 검증 + 선원 존재 확인 + 겹침 검사를 하고 오류 목록을 돌려준다.
    수정할 때는 자기 자신(exclude_id)은 겹침 검사에서 뺀다."""
    errors = validate_record(data)
    if errors:
        return errors
    if find_crew(int(data["crew_id"])) is None:
        return ["선택한 선원을 찾을 수 없습니다."]
    start_dt, end_dt = build_record_period(
        data["start_date"], data["start_time"], data["end_time"])
    # 자기 자신을 뺀 나머지 기록들과만 비교한다
    others = [r for r in load_records(int(data["crew_id"])) if r["id"] != exclude_id]
    overlaps = find_overlaps(start_dt, end_dt, others)
    return overlap_errors(overlaps)


def save_record(data):
    """검증을 통과한 기록을 DB에 저장하고 (시작일시, 종료일시)를 돌려준다."""
    start_dt, end_dt = build_record_period(
        data["start_date"], data["start_time"], data["end_time"])
    conn = get_connection()
    conn.execute(
        "INSERT INTO records (crew_id, record_type, start_dt, end_dt) VALUES (?, ?, ?, ?)",
        (int(data["crew_id"]), data["record_type"], start_dt, end_dt),
    )
    conn.commit()
    conn.close()
    return start_dt, end_dt


@app.route("/records/new", methods=["GET", "POST"])
def record_new():
    """기록 입력 화면 (GET: 폼, POST: 저장)"""
    # 주소에 crew_id 등이 있으면 미리 채워 준다 (저장 후 이어서 입력할 때 사용)
    data = {
        "crew_id": request.args.get("crew_id", ""),
        "record_type": "",
        "start_date": request.args.get("start_date", ""),
        "start_time": request.args.get("start_time", ""),
        "end_time": "",
    }
    errors = []

    if request.method == "POST":
        data = clean_record_form(request.form)
        errors = check_record_form(data)
        if not errors:
            start_dt, end_dt = save_record(data)
            type_name = RECORD_TYPES[data["record_type"]]
            flash(f"{type_name} 기록을 저장했습니다: {start_dt} ~ {end_dt}", "success")
            # 같은 선원이 선택된 폼으로 돌아간다.
            # 다음 기록은 보통 방금 기록이 끝난 때부터 시작하므로 그 날짜·시각을 채워 둔다.
            return redirect(url_for("record_new", crew_id=data["crew_id"],
                                    start_date=end_dt[:10], start_time=end_dt[11:]))

    # 처음 열었거나 오류가 있으면 폼을 다시 보여 준다 (입력값 유지)
    return render_template("record_form.html", data=data, errors=errors,
                           crews=get_all_crews(), record_types=RECORD_TYPES,
                           record=None)


# ---------------------------------------------------------------
# 근무·휴식 기록 조회·수정·삭제 (기능07)
# ---------------------------------------------------------------

def get_filters(args):
    """주소(쿼리스트링)에서 목록 필터 값을 꺼낸다.
    수정·삭제 후 '원래 보던 목록'으로 돌아갈 때도 이 값을 그대로 넘긴다."""
    return {
        "crew_id": args.get("crew_id", "").strip(),
        "date_from": args.get("date_from", "").strip(),
        "date_to": args.get("date_to", "").strip(),
        "record_type": args.get("record_type", "").strip(),
    }


def filter_args(filters):
    """빈 값은 빼고 주소에 붙일 필터만 돌려준다. (주소를 짧게 하려고)"""
    return {key: value for key, value in filters.items() if value != ""}


def check_filters(filters):
    """기간 필터를 검사해서 오류 문구 목록을 돌려준다."""
    errors = []
    for key, label in [("date_from", "시작일"), ("date_to", "종료일")]:
        if filters[key] and parse_date(filters[key]) is None:
            errors.append(f"{label} 형식이 올바르지 않습니다. (예: 2025-09-01)")
    if not errors and filters["date_from"] and filters["date_to"]:
        if filters["date_from"] > filters["date_to"]:
            errors.append("시작일이 종료일보다 늦습니다.")
    return errors


def search_records(filters):
    """필터 조건에 맞는 기록을 시작일시 순으로 돌려준다.
    기간은 '시작일시가 속한 날짜' 기준으로 거른다."""
    sql = "SELECT * FROM records WHERE crew_id = ?"
    params = [int(filters["crew_id"])]
    if filters["date_from"]:
        sql += " AND start_dt >= ?"
        params.append(filters["date_from"] + " 00:00")
    if filters["date_to"]:
        sql += " AND start_dt <= ?"
        params.append(filters["date_to"] + " 23:59")
    if filters["record_type"] in RECORD_TYPES:
        sql += " AND record_type = ?"
        params.append(filters["record_type"])
    sql += " ORDER BY start_dt"

    conn = get_connection()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return rows


def sum_hours(rows, record_type):
    """화면에 보이는 기록 중 한 구분(근무/휴식)의 길이 합계(시간)"""
    return sum(row["hours"] for row in rows if row["record_type"] == record_type)


def make_record_row(r):
    """DB 기록 한 줄을 화면에 보여 줄 값으로 바꾼다."""
    return {
        "id": r["id"],
        "start_dt": r["start_dt"],
        "end_dt": r["end_dt"],
        "type_name": RECORD_TYPES.get(r["record_type"], r["record_type"]),
        "record_type": r["record_type"],
        "hours": record_hours(r["start_dt"], r["end_dt"]),
        "next_day": is_next_day(r["start_dt"], r["end_dt"]),
    }


@app.route("/records")
def record_list():
    """선원(필수)·기간·구분으로 기록을 걸러서 시작일시 순으로 보여 준다."""
    filters = get_filters(request.args)
    errors = check_filters(filters)
    selected = None
    rows = []
    if filters["crew_id"].isdigit():
        selected = find_crew(int(filters["crew_id"]))
    if selected and not errors:
        rows = [make_record_row(r) for r in search_records(filters)]
    return render_template(
        "record_list.html", crews=get_all_crews(), record_types=RECORD_TYPES,
        filters=filters, back_args=filter_args(filters), errors=errors,
        selected=selected, rows=rows,
        work_total=sum_hours(rows, "WORK"), rest_total=sum_hours(rows, "REST"))


def get_record(record_id):
    """기록 하나를 찾아 돌려준다. 없으면 404 화면을 보여 준다."""
    if record_id > MAX_DB_ID:
        abort(404)
    conn = get_connection()
    record = conn.execute("SELECT * FROM records WHERE id = ?", (record_id,)).fetchone()
    conn.close()
    if record is None:
        abort(404)
    return record


def update_record(record_id, data):
    """검증을 통과한 값으로 기록을 고치고 (시작일시, 종료일시)를 돌려준다.
    선원(crew_id)은 바꾸지 않는다."""
    start_dt, end_dt = build_record_period(
        data["start_date"], data["start_time"], data["end_time"])
    conn = get_connection()
    conn.execute(
        "UPDATE records SET record_type = ?, start_dt = ?, end_dt = ? WHERE id = ?",
        (data["record_type"], start_dt, end_dt, record_id),
    )
    conn.commit()
    conn.close()
    return start_dt, end_dt


@app.route("/records/<int:record_id>/edit", methods=["GET", "POST"])
def record_edit(record_id):
    """기록 수정 화면 (GET: 기존 값이 채워진 폼, POST: 저장)"""
    record = get_record(record_id)
    back_args = filter_args(get_filters(request.args))  # 저장 후 돌아갈 목록의 필터
    back_args.setdefault("crew_id", str(record["crew_id"]))  # 필터가 없으면 그 선원 목록으로
    data = {
        "crew_id": str(record["crew_id"]),
        "record_type": record["record_type"],
        "start_date": record["start_dt"][:10],
        "start_time": record["start_dt"][11:],
        "end_time": record["end_dt"][11:],
    }
    errors = []

    if request.method == "POST":
        data = clean_record_form(request.form)
        # 선원은 바꿀 수 없으므로 폼에서 온 값 대신 원래 기록의 선원을 쓴다
        data["crew_id"] = str(record["crew_id"])
        errors = check_record_form(data, exclude_id=record_id)
        if not errors:
            start_dt, end_dt = update_record(record_id, data)
            type_name = RECORD_TYPES[data["record_type"]]
            flash(f"{type_name} 기록을 수정했습니다: {start_dt} ~ {end_dt}", "success")
            return redirect(url_for("record_list", **back_args))

    return render_template("record_form.html", data=data, errors=errors,
                           crews=get_all_crews(), record_types=RECORD_TYPES,
                           record=record, crew=find_crew(record["crew_id"]),
                           back_args=back_args)


@app.route("/records/<int:record_id>/delete", methods=["POST"])
def record_delete(record_id):
    """기록 삭제 (POST만 허용). 삭제 후 원래 필터 상태의 목록으로 돌아간다."""
    record = get_record(record_id)
    back_args = filter_args(get_filters(request.args))  # 삭제 후 돌아갈 목록의 필터
    back_args.setdefault("crew_id", str(record["crew_id"]))
    conn = get_connection()
    conn.execute("DELETE FROM records WHERE id = ?", (record_id,))
    conn.commit()
    conn.close()
    type_name = RECORD_TYPES.get(record["record_type"], record["record_type"])
    flash(f"{type_name} 기록을 삭제했습니다: {record['start_dt']} ~ {record['end_dt']}",
          "success")
    return redirect(url_for("record_list", **back_args))


# ---------------------------------------------------------------
# 결과 확인 (기능06)
#   판정은 모두 rest_calc.evaluate_day()가 한다. 여기서는 화면에 보여 줄 값만 모은다.
# ---------------------------------------------------------------

MAX_REPORT_DAYS = 366   # 한 번에 조회할 수 있는 최대 일수 (너무 긴 기간은 느려지므로)

# 필터 버튼: 주소의 result 값 → 보여 줄 판정
RESULT_FILTERS = {"FAIL": FAIL, "LACK": LACK, "OK": OK}


def get_report_filters(args, slots):
    """조회 조건을 꺼낸다. 기간이 비어 있으면 그 선원의 첫 기록일~마지막 기록일로 채운다."""
    filters = {
        "crew_id": args.get("crew_id", "").strip(),
        "date_from": args.get("date_from", "").strip(),
        "date_to": args.get("date_to", "").strip(),
        "result": args.get("result", "").strip(),
    }
    if slots:
        dates = get_date_range(slots)   # 기록이 있는 첫 날짜 ~ 마지막 날짜
        if not filters["date_from"]:
            filters["date_from"] = dates[0]
        if not filters["date_to"]:
            filters["date_to"] = dates[-1]
    return filters


def make_report_row(slots, date_text):
    """하루치 판정 결과와 그날 00:00~24:00의 근무·휴식·미기록 시간을 묶는다."""
    row = evaluate_day(slots, date_text)   # 판정은 rest_calc에 맡긴다
    row["hours"] = count_day_hours(slots, date_text)
    return row


def count_results(rows):
    """상단 요약: 조회 일수와 판정별 일수"""
    judgements = [row["judgement"] for row in rows]
    return {"total": len(rows), "ok": judgements.count(OK),
            "fail": judgements.count(FAIL), "lack": judgements.count(LACK)}


@app.route("/report")
def report():
    """선원·기간을 골라 일자별 충족/미충족/기록 부족을 보여 준다."""
    crew_id = request.args.get("crew_id", "").strip()
    selected = find_crew(int(crew_id)) if crew_id.isdigit() else None
    slots = records_to_slots(get_crew_records(selected["id"])) if selected else {}
    filters = get_report_filters(request.args, slots)

    errors = check_filters(filters)
    rows = []
    if selected and not errors and filters["date_from"] and filters["date_to"]:
        dates = make_date_list(filters["date_from"], filters["date_to"])
        if len(dates) > MAX_REPORT_DAYS:
            errors.append(f"조회 기간은 최대 {MAX_REPORT_DAYS}일까지 가능합니다.")
        else:
            rows = [make_report_row(slots, d) for d in dates]

    summary = count_results(rows)
    shown = RESULT_FILTERS.get(filters["result"])   # None이면 전체
    if shown:
        rows = [row for row in rows if row["judgement"] == shown]

    return render_template(
        "report.html", crews=get_all_crews(), filters=filters, errors=errors,
        selected=selected, has_records=bool(slots), rows=rows, summary=summary,
        result_filters=RESULT_FILTERS)


# ---------------------------------------------------------------
# 선원별 휴식시간 대시보드 (9단계)
#   판정은 rest_calc.evaluate_day()를 그대로 쓴다.
#   차트에 필요한 값(날짜, 값, 색)은 모두 여기서 만들고,
#   자바스크립트(static/dashboard.js)는 받은 값으로 그리기만 한다.
# ---------------------------------------------------------------

# 판정별 차트 색 (Bootstrap 색과 맞춤: 초록=충족, 빨강=미충족, 회색=기록 부족)
JUDGEMENT_COLORS = {OK: "#198754", FAIL: "#dc3545", LACK: "#adb5bd"}


def calc_compliance_rate(ok_days, fail_days):
    """준수율(%) = 충족 일수 / (충족 일수 + 미충족 일수) × 100
    기록 부족 일수는 판정할 수 없으므로 분모에서 뺀다.
    분모가 0이면 계산할 수 없으므로 None을 돌려준다. (화면에는 '판정 불가')"""
    total = ok_days + fail_days
    if total == 0:
        return None
    return round(ok_days / total * 100, 1)


def make_summary(rows):
    """판정별 일수와 준수율을 묶어서 돌려준다."""
    summary = count_results(rows)   # total, ok, fail, lack
    summary["rate"] = calc_compliance_rate(summary["ok"], summary["fail"])
    return summary


def evaluate_period(crew_id, date_from, date_to):
    """한 선원의 기간 내 날짜별 판정 결과 목록을 돌려준다."""
    slots = records_to_slots(get_crew_records(crew_id))
    return [evaluate_day(slots, d) for d in make_date_list(date_from, date_to)]


def make_chart_data(rows, summary):
    """차트 3개에 필요한 값을 만든다. (Jinja의 tojson으로 자바스크립트에 넘긴다)"""
    return {
        "labels": [row["date"] for row in rows],
        # 24시간 기준 최소 휴식 막대: 값과 판정별 색
        "min_rest_24h": [row["check_24h"]["rest"] for row in rows],
        "colors_24h": [JUDGEMENT_COLORS.get(row["check_24h"]["judgement"], "#adb5bd")
                       for row in rows],
        "standard_24h": MIN_REST_24H,
        # 7일 휴식 합계 선: 7일 판정이 '기록 부족'인 날은 None(→ null)으로 선을 끊는다
        "rest_7d": [None if row["check_7d"]["judgement"] == LACK else row["check_7d"]["rest"]
                    for row in rows],
        "standard_7d": MIN_REST_7D,
        # 종합 판정 도넛
        "donut_labels": [OK, FAIL, LACK],
        "donut_values": [summary["ok"], summary["fail"], summary["lack"]],
        "donut_colors": [JUDGEMENT_COLORS[OK], JUDGEMENT_COLORS[FAIL], JUDGEMENT_COLORS[LACK]],
    }


def make_compare_rows(crews, date_from, date_to, selected_id):
    """같은 조회 기간으로 전체 선원의 판정 일수와 준수율을 구한다."""
    compare = []
    for crew in crews:
        summary = make_summary(evaluate_period(crew["id"], date_from, date_to))
        compare.append({"crew": crew, "summary": summary,
                        "is_selected": crew["id"] == selected_id})
    return compare


@app.route("/dashboard")
def dashboard():
    """선원·기간을 골라 판정 요약 카드, 차트 3개, 미충족 목록, 선원 비교표를 보여 준다."""
    crew_id = request.args.get("crew_id", "").strip()
    selected = find_crew(int(crew_id)) if crew_id.isdigit() else None
    slots = records_to_slots(get_crew_records(selected["id"])) if selected else {}
    filters = get_report_filters(request.args, slots)   # 기간이 비면 첫~마지막 기록일

    errors = check_filters(filters)
    rows, compare = [], []
    if not errors and filters["date_from"] and filters["date_to"]:
        dates = make_date_list(filters["date_from"], filters["date_to"])
        if len(dates) > MAX_REPORT_DAYS:
            errors.append(f"조회 기간은 최대 {MAX_REPORT_DAYS}일까지 가능합니다.")
        else:
            if selected:
                rows = [evaluate_day(slots, d) for d in dates]
            compare = make_compare_rows(get_all_crews(), filters["date_from"],
                                        filters["date_to"], selected["id"] if selected else None)

    summary = make_summary(rows)
    return render_template(
        "dashboard.html", crews=get_all_crews(), filters=filters, errors=errors,
        selected=selected, has_records=bool(slots), rows=rows, summary=summary,
        fail_rows=[row for row in rows if row["judgement"] == FAIL],
        chart=make_chart_data(rows, summary), compare=compare)


# ---------------------------------------------------------------
# 오류 화면 (Flask 기본 영어 화면 대신 한글 안내를 보여 준다)
# ---------------------------------------------------------------
@app.errorhandler(404)
def page_not_found(error):
    """없는 주소나 없는 선원·기록 번호로 접근했을 때"""
    return render_template("error.html", title="페이지를 찾을 수 없습니다",
                           message="주소가 잘못되었거나, 이미 삭제된 선원·기록입니다."), 404


@app.errorhandler(405)
def method_not_allowed(error):
    """삭제 주소를 주소창에 직접 입력하는 등 허용되지 않은 방식으로 요청했을 때"""
    return render_template("error.html", title="허용되지 않은 요청입니다",
                           message="화면의 버튼을 눌러서 진행해 주세요."), 405


@app.errorhandler(500)
def server_error(error):
    """프로그램 내부 오류 (스마트폰 접속 모드처럼 debug가 꺼져 있을 때 보인다)"""
    return render_template("error.html", title="처리 중 오류가 발생했습니다",
                           message="잠시 후 다시 시도해 주세요."), 500


# ---------------------------------------------------------------
# 실행 모드 (PC 전용 / 스마트폰 접속)
# ---------------------------------------------------------------
PHONE_PORT = 5000


def find_pc_ip():
    """같은 Wi-Fi의 스마트폰이 접속할 PC의 IPv4 주소를 찾는다.

    UDP 소켓을 외부 주소(8.8.8.8)로 '연결'만 해 보면, 운영체제가 실제로 쓰는
    네트워크(Wi-Fi 등)의 내 IP를 알려 준다. 실제로 데이터를 보내지는 않는다.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return None          # 네트워크에 연결되어 있지 않음
    finally:
        sock.close()


def print_phone_guide(ip):
    """스마트폰 접속 방법을 화면(터미널)에 출력한다."""
    print("=" * 50)
    print(" 스마트폰 접속 모드")
    print("=" * 50)
    if ip:
        print(f" 스마트폰 브라우저에 입력할 주소: http://{ip}:{PHONE_PORT}")
    else:
        print(" PC의 IP 주소를 찾지 못했습니다. Wi-Fi 연결을 확인하세요.")
        print(" (PowerShell에서 ipconfig 를 실행해 IPv4 주소를 직접 확인할 수 있습니다)")
    print(" - 스마트폰과 PC가 같은 Wi-Fi에 연결되어 있어야 합니다.")
    print(" - 서버를 끝내려면 이 창에서 Ctrl+C 를 누르세요.")
    print("=" * 50)


if __name__ == "__main__":
    # 실행할 때 DB 파일이 없으면 자동으로 만든다
    init_db_if_needed()

    if "--phone" in sys.argv:
        # python app.py --phone : 같은 Wi-Fi의 스마트폰에서 접속 가능
        # host=0.0.0.0 은 '다른 기기의 접속도 받는다'는 뜻이다.
        # 외부에 열리므로 debug는 반드시 끈다(debug=False).
        print_phone_guide(find_pc_ip())
        app.run(host="0.0.0.0", port=PHONE_PORT, debug=False)
    else:
        # python app.py : 이 PC에서만 접속 (http://127.0.0.1:5000)
        # debug=True: 코드를 고치면 서버가 자동으로 다시 시작된다
        app.run(host="127.0.0.1", debug=True)
