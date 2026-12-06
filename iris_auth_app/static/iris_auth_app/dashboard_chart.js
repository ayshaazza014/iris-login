const attendanceCanvas = document.getElementById("attendance-overview-chart");

if (attendanceCanvas && window.Chart) {
    const attendance = Array.from(document.querySelectorAll("[data-attendance-percentage]"), (row) => ({
        subject: row.querySelector("th").textContent.trim(),
        percentage: Number(row.dataset.attendancePercentage),
    }));
    const chartContainer = attendanceCanvas.parentElement;
    const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const theme = getComputedStyle(chartContainer);
    const color = (token) => theme.getPropertyValue(token).trim();
    const axisColor = color("--campus-muted");
    const lineColor = color("--campus-border");

    if (attendance.length && attendance.every((record) => Number.isFinite(record.percentage))) {
        chartContainer.style.setProperty("--chart-height", `${Math.max(192, attendance.length * 34 + 36)}px`);
        chartContainer.hidden = false;
        new window.Chart(attendanceCanvas, {
            type: "bar",
            data: {
                labels: attendance.map((record) => record.subject),
                datasets: [{
                    label: "Attendance",
                    data: attendance.map((record) => record.percentage),
                    backgroundColor: color("--chart-bar"),
                    hoverBackgroundColor: color("--campus-primary"),
                    borderRadius: 5,
                    maxBarThickness: 22,
                }],
            },
            options: {
                indexAxis: "y",
                maintainAspectRatio: false,
                animation: !reducedMotion,
                scales: {
                    x: {
                        min: 0,
                        max: 100,
                        border: { color: lineColor },
                        grid: { color: lineColor },
                        ticks: { color: axisColor, stepSize: 25, callback: (value) => `${value}%` },
                    },
                    y: {
                        border: { color: lineColor },
                        grid: { display: false },
                        ticks: {
                            color: axisColor,
                            autoSkip: false,
                            callback(value) {
                                const label = this.getLabelForValue(value);
                                const limit = this.chart.width < 370 ? 15 : 25;
                                return label.length > limit ? `${label.slice(0, limit - 1)}…` : label;
                            },
                        },
                    },
                },
                plugins: {
                    legend: { display: false },
                    tooltip: {
                        backgroundColor: color("--portal-night"),
                        titleColor: color("--theme-on-dark"),
                        bodyColor: color("--theme-on-dark"),
                        callbacks: { label: ({ raw }) => `Attendance: ${raw}%` },
                    },
                },
            },
        });
        document.querySelector("[data-chart-disclosure]").open = false;
    }
}
