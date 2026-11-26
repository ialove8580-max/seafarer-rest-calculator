// dashboard.js - 대시보드 차트 3개를 그린다.
// 값과 색은 모두 Flask(app.py)에서 계산해 chartData로 넘겨준다.
// 이 파일은 받은 값으로 차트를 그리기만 한다. (판정 계산 없음)

// 기준선: 모든 날짜에 같은 값(예: 10)을 갖는 점선
function makeStandardLine(label, value, count) {
    return {
        type: "line",
        label: label,
        data: new Array(count).fill(value),
        borderColor: "#6c757d",
        borderWidth: 2,
        borderDash: [6, 4],
        pointRadius: 0,
        fill: false,
    };
}

// 1) 24시간 기준 최소 휴식 막대그래프
new Chart(document.getElementById("chart24h"), {
    type: "bar",
    data: {
        labels: chartData.labels,
        datasets: [
            {
                type: "bar",
                label: "최소 휴식(시간)",
                data: chartData.min_rest_24h,
                backgroundColor: chartData.colors_24h,  // 판정별 색 (초록·빨강·회색)
                borderRadius: 4,
            },
            makeStandardLine("기준 " + chartData.standard_24h + "시간",
                             chartData.standard_24h, chartData.labels.length),
        ],
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,   // 감싼 div 높이에 맞춘다
        scales: { y: { beginAtZero: true, suggestedMax: 24, title: { display: true, text: "시간" } } },
    },
});

// 2) 7일 휴식 합계 선그래프 (값이 null인 날은 선이 끊긴다)
new Chart(document.getElementById("chart7d"), {
    type: "line",
    data: {
        labels: chartData.labels,
        datasets: [
            {
                label: "7일 휴식 합계(시간)",
                data: chartData.rest_7d,
                borderColor: "#0d6efd",
                backgroundColor: "#0d6efd",
                borderWidth: 2,
                pointRadius: 3,
                spanGaps: false,   // null을 건너뛰어 잇지 않는다 → 선이 끊김
            },
            makeStandardLine("기준 " + chartData.standard_7d + "시간",
                             chartData.standard_7d, chartData.labels.length),
        ],
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true, title: { display: true, text: "시간" } } },
    },
});

// 3) 종합 판정 도넛 차트
new Chart(document.getElementById("chartDonut"), {
    type: "doughnut",
    data: {
        labels: chartData.donut_labels,
        datasets: [{
            data: chartData.donut_values,
            backgroundColor: chartData.donut_colors,
            borderColor: "#ffffff",
            borderWidth: 2,
        }],
    },
    options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { position: "bottom" } },
    },
});
