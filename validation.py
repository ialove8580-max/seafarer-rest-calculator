# validation.py - 입력값 검증을 담당하는 파일
# (DB나 Flask를 쓰지 않고, 값만 보고 검사한다)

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
