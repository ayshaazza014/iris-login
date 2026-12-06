(() => {
    const report = document.querySelector('#office-report-results');
    const filter = document.querySelector('.report-filter');
    const error = document.querySelector('#office-report-error');
    const Chart = window.Chart;
    if (!report || !Chart) return;

    function renderCharts() {
        const source = report.querySelector('#office-report-chart-data');
        if (!source) return;
        const data = JSON.parse(source.textContent);
        const theme = getComputedStyle(report);
        const color = (token) => theme.getPropertyValue(token).trim();
        const axisColor = color('--campus-muted');
        const lineColor = color('--campus-border');
        for (const canvas of report.querySelectorAll('[data-office-chart]')) {
            if (Chart.getChart(canvas)) continue;
            const rows = data[canvas.dataset.officeChart];
            canvas.parentElement.hidden = false;
            new Chart(canvas, {
                type: 'bar',
                data: {
                    labels: rows.map(([label]) => label),
                    datasets: [{
                        data: rows.map(([, value]) => value),
                        backgroundColor: color('--chart-bar'),
                        hoverBackgroundColor: color('--campus-primary'),
                        borderRadius: 4,
                    }],
                },
                options: {
                    indexAxis: 'y', responsive: true, maintainAspectRatio: false,
                    animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
                    plugins: {
                        legend: { display: false },
                        tooltip: {
                            backgroundColor: color('--portal-night'),
                            titleColor: color('--theme-on-dark'),
                            bodyColor: color('--theme-on-dark'),
                        },
                    },
                    scales: {
                        x: {
                            beginAtZero: true,
                            border: { color: lineColor },
                            grid: { color: lineColor },
                            ticks: { color: axisColor, precision: 0 },
                        },
                        y: { border: { color: lineColor }, grid: { color: lineColor }, ticks: { color: axisColor } },
                    },
                },
            });
        }
    }

    document.body.addEventListener('htmx:beforeSwap', (event) => {
        if (event.detail.target !== report || !event.detail.shouldSwap) return;
        for (const canvas of report.querySelectorAll('[data-office-chart]')) {
            Chart.getChart(canvas)?.destroy();
        }
    });
    document.body.addEventListener('htmx:afterSwap', (event) => {
        if (event.detail.target === report) renderCharts();
    });
    if (filter && error) {
        filter.addEventListener('htmx:beforeRequest', () => {
            report.setAttribute('aria-busy', 'true');
            error.hidden = true;
        });
        filter.addEventListener('htmx:afterRequest', () => {
            report.removeAttribute('aria-busy');
        });
        for (const event of ['htmx:responseError', 'htmx:sendError', 'htmx:timeout']) {
            filter.addEventListener(event, () => { error.hidden = false; });
        }
    }
    renderCharts();
})();
