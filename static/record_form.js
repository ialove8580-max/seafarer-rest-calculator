// record_form.js - 기록 입력 화면에서 종료일시 미리보기를 보여 준다.
// (실제 저장할 때는 서버에서 다시 계산하고 검사한다. 이 미리보기는 안내용이다.)

// 숫자를 두 자리 글자로 바꾼다. 예) 5 → "05"
function twoDigits(n) {
    return String(n).padStart(2, "0");
}

// "2025-09-01" 문자열에 하루를 더해 "2025-09-02"로 돌려준다.
function addOneDay(dateText) {
    const parts = dateText.split("-");
    // 월은 0부터 시작하므로 1을 뺀다. 일에 +1 하면 월말·연말도 자동으로 넘어간다.
    const d = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]) + 1);
    return d.getFullYear() + "-" + twoDigits(d.getMonth() + 1) + "-" + twoDigits(d.getDate());
}

// "HH:MM"을 분으로 바꾼다. 예) "06:30" → 390
function toMinutes(timeText) {
    const parts = timeText.split(":");
    return Number(parts[0]) * 60 + Number(parts[1]);
}

// 미리보기 문구와 색상을 바꾼다.
function showPreview(text, colorClass) {
    const preview = document.getElementById("end_preview");
    preview.textContent = text;
    preview.className = "form-text mb-3 " + colorClass;
}

// 입력값이 바뀔 때마다 미리보기 문구를 새로 쓴다.
function updatePreview() {
    const date = document.getElementById("start_date").value;
    const start = document.getElementById("start_time").value;
    const end = document.getElementById("end_time").value;

    if (!date || !start || !end) {
        showPreview("종료 시각이 시작 시각보다 이르면 종료는 다음 날로 계산됩니다.", "");
        return;
    }

    const startMin = toMinutes(start);
    let endMin = toMinutes(end);

    if (startMin % 30 !== 0 || endMin % 30 !== 0) {
        showPreview("시각은 30분 단위(00분 또는 30분)로만 입력할 수 있습니다.", "text-danger");
        return;
    }
    if (startMin === endMin) {
        showPreview("시작과 종료 시각이 같습니다. 24시간 연속 기록은 나누어 입력하세요.", "text-danger");
        return;
    }

    let text;
    if (endMin < startMin) {
        // 자정을 넘김 → 종료는 다음 날
        endMin = endMin + 24 * 60;
        text = "종료: " + addOneDay(date) + " " + end + " (다음 날)";
    } else {
        text = "종료: " + date + " " + end;
    }
    const hours = (endMin - startMin) / 60;
    showPreview(text + " · 길이 " + hours + "시간", "fw-bold text-primary");
}

// 세 입력칸 중 하나라도 바뀌면 미리보기를 갱신한다.
["start_date", "start_time", "end_time"].forEach(function (id) {
    const input = document.getElementById(id);
    if (input) {
        input.addEventListener("input", updatePreview);
    }
});

// 오류로 폼이 다시 열렸을 때도 바로 미리보기를 보여 준다.
if (document.getElementById("end_preview")) {
    updatePreview();
}
