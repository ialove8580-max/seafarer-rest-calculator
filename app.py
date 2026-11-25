# app.py - 웹 화면(라우트)을 담당하는 파일
from flask import Flask, abort, flash, redirect, render_template, request, url_for

from db import get_connection, init_db_if_needed
from validation import (
    RANKS, RECORD_TYPES, build_record_period, clean_crew_form, clean_record_form,
    find_overlaps, is_next_day, overlap_errors, record_hours, validate_crew,
    validate_record,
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

def find_crew(crew_id):
    """선원 한 명을 찾아 돌려준다. 없으면 None."""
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


def check_record_form(data):
    """입력값 검증 + 선원 존재 확인 + 겹침 검사를 하고 오류 목록을 돌려준다."""
    errors = validate_record(data)
    if errors:
        return errors
    if find_crew(int(data["crew_id"])) is None:
        return ["선택한 선원을 찾을 수 없습니다."]
    start_dt, end_dt = build_record_period(
        data["start_date"], data["start_time"], data["end_time"])
    overlaps = find_overlaps(start_dt, end_dt, load_records(int(data["crew_id"])))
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
                           crews=get_all_crews(), record_types=RECORD_TYPES)


def make_record_row(r):
    """DB 기록 한 줄을 화면에 보여 줄 값으로 바꾼다."""
    return {
        "start_dt": r["start_dt"],
        "end_dt": r["end_dt"],
        "type_name": RECORD_TYPES.get(r["record_type"], r["record_type"]),
        "record_type": r["record_type"],
        "hours": record_hours(r["start_dt"], r["end_dt"]),
        "next_day": is_next_day(r["start_dt"], r["end_dt"]),
    }


@app.route("/records")
def record_list():
    """선원을 선택하면 그 선원의 기록을 시작일시 순으로 보여 준다."""
    crew_id = request.args.get("crew_id", "")
    selected = None
    rows = []
    if crew_id.isdigit():
        selected = find_crew(int(crew_id))
    if selected:
        rows = [make_record_row(r) for r in load_records(selected["id"])]
    return render_template("record_list.html", crews=get_all_crews(),
                           crew_id=crew_id, selected=selected, rows=rows)


if __name__ == "__main__":
    # 실행할 때 DB 파일이 없으면 자동으로 만든다
    init_db_if_needed()
    # debug=True: 코드를 고치면 서버가 자동으로 다시 시작된다
    app.run(debug=True)
