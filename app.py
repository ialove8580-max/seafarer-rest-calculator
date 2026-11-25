# app.py - 웹 화면(라우트)을 담당하는 파일
from flask import Flask, abort, flash, redirect, render_template, request, url_for

from db import get_connection, init_db_if_needed
from validation import RANKS, clean_crew_form, validate_crew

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

def get_crew(crew_id):
    """선원 한 명을 찾아 돌려준다. 없으면 404 화면을 보여 준다."""
    conn = get_connection()
    crew = conn.execute("SELECT * FROM crew WHERE id = ?", (crew_id,)).fetchone()
    conn.close()
    if crew is None:
        abort(404)
    return crew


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
    conn = get_connection()
    crews = conn.execute("SELECT * FROM crew ORDER BY vessel_name, name").fetchall()
    conn.close()
    return render_template("crew_list.html", crews=crews)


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


if __name__ == "__main__":
    # 실행할 때 DB 파일이 없으면 자동으로 만든다
    init_db_if_needed()
    # debug=True: 코드를 고치면 서버가 자동으로 다시 시작된다
    app.run(debug=True)
