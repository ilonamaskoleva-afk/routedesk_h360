(() => {
    let refreshInProgress = false;
    const escape = value => escapeHtml(String(value ?? ''));
    const formatHours = value => value == null ? '—' : `${Number(value).toFixed(1)} ч`;
    const connectedManager = () =>
        RouteDeskAPI.isConnected() && RouteDeskAPI.getCurrentUser()?.role === 'manager';

    function renderDepartmentScores(departments) {
        const table = document.querySelector('#departments table');
        if (!table) return;
        table.querySelector('thead').innerHTML =
            '<tr><th>Подразделение</th><th>Заявок</th><th>Открыто</th><th>Решено</th><th>Перенаправления</th><th>Ср. срок</th><th>Оценка</th></tr>';
        table.querySelector('tbody').innerHTML = departments.map(item =>
            `<tr><td><b>${escape(item.category)}</b><div class="small muted">${escape(item.department)}</div></td>
                <td>${item.tickets}</td><td>${item.open_tickets}</td><td>${item.resolved_tickets}</td>
                <td>${item.reroute_events} (${Math.round(item.reroute_rate * 100)}%)</td>
                <td>${formatHours(item.average_resolution_hours)}</td>
                <td>${item.score == null ? 'Недостаточно данных' : `${item.score}/100`}</td></tr>`
        ).join('') || '<tr><td colspan="7">Нет данных по подразделениям</td></tr>';
        const cards = document.querySelectorAll('#departments .grid.two .card');
        const renderBars = (title, key) => {
            const max = Math.max(1, ...departments.map(item => Number(item[key]) || 0));
            return `<h3>${title}</h3>${departments.map(item => {
                const value = Number(item[key]) || 0;
                return `<div class="metric-line"><b>${escape(item.category)}</b>
                    <div class="barline"><i style="width:${Math.round(value / max * 100)}%"></i></div><em>${value}</em></div>`;
            }).join('')}`;
        };
        if (cards[0]) cards[0].innerHTML = renderBars('Открытая нагрузка', 'open_tickets');
        if (cards[1]) cards[1].innerHTML = renderBars('Решённые заявки за всё время', 'resolved_tickets');
    }

    function renderActivityChart(activity) {
        const chart = document.querySelector('#manager svg.chart');
        if (!chart) return;
        const width = 600, left = 38, right = 580, top = 25, bottom = 185;
        const max = Math.max(1, ...activity.flatMap(day => [day.created, day.resolved]));
        const points = key => activity.map((day, index) => {
            const x = left + (activity.length > 1 ? index * (right - left) / (activity.length - 1) : (right - left) / 2);
            return `${x},${bottom - day[key] / max * (bottom - top)}`;
        }).join(' ');
        chart.innerHTML = `<g stroke="#ecebfa"><path d="M${left} 25H${right}M${left} 78H${right}M${left} 132H${right}M${left} ${bottom}H${right}"/></g>
            <polyline points="${points('created')}" fill="none" stroke="#654be6" stroke-width="4" stroke-linecap="round"/>
            <polyline points="${points('resolved')}" fill="none" stroke="#4389f5" stroke-width="3"/>
            <g fill="#7b80a6" font-size="12">${activity.map((day, index) => {
                const x = left + (activity.length > 1 ? index * (right - left) / (activity.length - 1) : (right - left) / 2);
                return `<text x="${x - 12}" y="207">${new Date(`${day.date}T00:00:00`).toLocaleDateString('ru-RU', {day:'2-digit',month:'2-digit'})}</text>`;
            }).join('')}</g>`;
    }

    function renderManagerOverview(overview, activity) {
        const cards = document.querySelectorAll('#manager .kpi');
        const values = [
            overview.total_tickets,
            formatHours(overview.average_resolution_hours),
            overview.open_tickets,
            overview.reroute_events
        ];
        const labels = ['Всего заявок', 'Среднее время решения', 'Открыто сейчас', 'Событий перенаправления'];
        cards.forEach((card, index) => {
            const value = card.querySelector('strong');
            const label = card.querySelector('.small');
            if (value) value.textContent = values[index] ?? '—';
            if (label) label.textContent = labels[index] ?? '';
        });
        const summary = document.querySelector('#manager .grid.two .card:nth-child(2)');
        if (summary) {
            summary.innerHTML = `<h3>Состояние заявок</h3>
                <div class="metric-line"><b>Открыто</b><div class="barline"><i style="width:${overview.total_tickets ? Math.min(100, overview.open_tickets / overview.total_tickets * 100) : 0}%"></i></div><em>${overview.open_tickets}</em></div>
                <div class="metric-line"><b>Решено</b><div class="barline"><i style="width:${overview.total_tickets ? overview.resolved_tickets / overview.total_tickets * 100 : 0}%;background:var(--green)"></i></div><em>${overview.resolved_tickets}</em></div>
                <p class="small muted">Фактические данные backend. SLA и дедлайны пока не настроены.</p>
                <div class="row"><span class="muted small">Перенаправления</span><b>${overview.reroute_events}</b></div>`;
        }
        renderActivityChart(activity);
        const reportCards = document.querySelectorAll('#reports .grid.three .result');
        const reportValues = [
            [overview.total_tickets, 'Всего сохранено в backend'],
            [overview.resolved_tickets, 'Решено'],
            [overview.reroute_events, 'Событий перенаправления']
        ];
        const reportLabels = ['Создано', 'Решено', 'Перенаправлено'];
        reportCards.forEach((card, index) => {
            if (!reportValues[index]) return;
            const heading = card.querySelector('h2');
            const text = card.querySelectorAll('span');
            if (heading) heading.textContent = reportValues[index][0];
            if (text[0]) text[0].textContent = reportLabels[index];
            if (text[1]) {
                text[1].textContent = reportValues[index][1];
                text[1].className = 'small muted';
            }
        });
    }

    function renderDispatchPanel(tickets, executors, departments) {
        const workloadKpis = document.querySelectorAll('#workload .kpi');
        const workloadValues = [
            tickets.filter(ticket => ticket.status === 'new').length,
            tickets.filter(ticket => ticket.status === 'in_progress').length,
            tickets.filter(ticket => ['high', 'urgent'].includes(ticket.priority) && ticket.status !== 'resolved').length
        ];
        const workloadLabels = ['В очереди', 'В работе', 'Высокий приоритет'];
        workloadKpis.forEach((card, index) => {
            const value = card.querySelector('strong');
            const label = card.querySelector('.small');
            if (value) value.textContent = workloadValues[index] ?? 0;
            if (label) label.textContent = workloadLabels[index] ?? '';
        });
        const workloadCards = document.querySelectorAll('#workload .grid.two .card');
        if (workloadCards[0]) {
            const open = tickets.filter(ticket => ticket.status !== 'resolved').length;
            const assigned = tickets.filter(ticket => ticket.assignee_id != null && ticket.status !== 'resolved').length;
            workloadCards[0].innerHTML = `<h3>Текущая очередь</h3>
                <div class="metric-line"><b>Открыто</b><div class="barline"><i style="width:${tickets.length ? Math.min(100, open / tickets.length * 100) : 0}%"></i></div><em>${open}</em></div>
                <div class="metric-line"><b>Назначено</b><div class="barline"><i style="width:${tickets.length ? Math.min(100, assigned / tickets.length * 100) : 0}%;background:var(--green)"></i></div><em>${assigned}</em></div>
                <p class="small muted">Срез по сохранённым заявкам; SLA и нормативы сроков не заданы.</p>`;
        }
        if (workloadCards[1]) {
            workloadCards[1].innerHTML = `<h3>Нагрузка подразделений</h3>
                ${departments.slice().sort((a, b) => b.open_tickets - a.open_tickets).map(item =>
                    `<div class="metric-line"><b>${escape(item.category)}</b><div class="barline"><i style="width:${Math.min(100, item.open_tickets * 10)}%"></i></div><em>${item.open_tickets}</em></div>`
                ).join('')}`;
        }
        let panel = document.getElementById('managerDispatchPanel');
        if (!panel) {
            panel = document.createElement('div');
            panel.id = 'managerDispatchPanel';
            panel.className = 'grid two';
            panel.style.marginTop = '16px';
            document.getElementById('workload').appendChild(panel);
        }
        const queue = tickets.filter(ticket => ticket.status === 'new');
        panel.innerHTML = `<div class="card"><h3>Скоринг исполнителей</h3>
            <p class="small muted">Сравнение только внутри одного подразделения: 50% текущая нагрузка, 30% закрытия за 30 дней, 20% средний срок закрытых за 30 дней. Балл показывается при наличии минимум 3 закрытых заявок за период; иначе рекомендация опирается на текущую нагрузку. Это эвристика, не вероятность и не оценка компетенций.</p>
            ${executors.map(worker => {
                const basis = worker.score_basis || {};
                const evidence = `Назначено всего: ${worker.assigned_tickets} · закрыто за 30 дней: ${worker.completed_last_30_days} · в расчёте срока: ${worker.resolution_sample_size_30d}`;
                const comparison = worker.score == null
                    ? 'Сравнительный балл не рассчитан; рекомендация опирается на текущую нагрузку.'
                    : `Сравнение с ${worker.comparison_count} другими исполнителями подразделения.`;
                return `<div class="ticket"><div style="flex:1"><b>${escape(worker.executor)}</b>
                    <p>${escape(worker.department || 'Без подразделения')} · активных заявок: ${worker.active_tickets}</p>
                    <p>Среднее время решения за 30 дней: ${formatHours(worker.average_resolution_hours)}</p>
                    <p class="small muted">${evidence}</p>
                    <p class="small muted">Факторы: нагрузка ${basis.load ?? '—'}/100 · закрытия ${basis.completed ?? '—'}/100 · срок ${basis.resolution_time ?? '—'}/100. ${comparison}</p></div>
                    <span class="pill">${worker.score == null ? 'Нет балла' : `${worker.score}/100`}</span></div>`;
            }).join('') || '<p class="muted small">Исполнители не настроены.</p>'}
            </div><div class="card"><h3>Подтверждение назначения</h3>
            <p class="small muted">Новая заявка остаётся в очереди, пока руководитель не подтвердит назначение.</p>
            ${queue.map(ticket => {
                const recommendation = ticket.recommended_assignee;
                return `<div class="ticket"><div style="flex:1"><b>№${Number(ticket.id)} · ${escape(ticket.category)}</b>
                    <p>${escape(ticket.description)}</p>
                    <p>${recommendation
                        ? `Рекомендация: ${escape(recommendation.executor)} · ${recommendation.score == null ? 'без сравнительного балла' : `${recommendation.score}/100`} · активных ${recommendation.active_tickets} · закрыто за 30 дней ${recommendation.completed_last_30_days}`
                        : 'В этом подразделении нет доступных исполнителей.'}</p></div>
                    ${recommendation ? `<button class="primary" onclick="confirmRecommendedAssignment(${Number(ticket.id)},${Number(recommendation.executor_id)})">Подтвердить</button>` : ''}
                    </div>`;
            }).join('') || '<p class="muted small">Нет новых заявок для назначения.</p>'}
            </div>`;
    }

    function renderProblemInsights(data) {
        let panel = document.getElementById('repeatIssueInsights');
        if (!panel) {
            panel = document.createElement('div');
            panel.id = 'repeatIssueInsights';
            panel.className = 'card';
            panel.style.marginTop = '16px';
            document.getElementById('reports').appendChild(panel);
        }
        const repeated = data.repeated_issues || [];
        const recommendations = data.recommendations || [];
        panel.innerHTML = `<h3>Повторяющиеся проблемы за ${Number(data.period_days)} дней</h3>
            <p class="small muted">Проанализировано обращений: ${Number(data.sample_size)}. Группировка по категории, извлечённому объекту и месту; это сигнал для проверки, а не установленная причина.</p>
            ${repeated.map(item => `<div class="ticket"><div style="flex:1"><b>${escape(item.category)} · ${escape(item.issue)}</b>
                <p>${item.location ? `Место: ${escape(item.location)} · ` : ''}${item.tickets} обращений · открыто ${item.open_tickets}</p></div></div>`
            ).join('') || '<p class="muted small">Повторяющихся проблем пока не обнаружено.</p>'}
            <h3 style="margin-top:18px">Профилактические рекомендации</h3>
            ${recommendations.map(item => `<div class="ticket"><div class="ticket-icon">⌁</div>
                <div><b>${escape(item.scope)}</b><p>${escape(item.action)}</p></div></div>`
            ).join('') || '<p class="muted small">Рекомендации появятся при повторных обращениях или устойчивых очередях.</p>'}`;
    }

    window.confirmRecommendedAssignment = async function(ticketId, assigneeId) {
        const assigned = await RouteDeskAPI.assignTicket(ticketId, assigneeId);
        if (!assigned) {
            toast(RouteDeskAPI.getLastError?.() || 'Не удалось назначить исполнителя.');
            return;
        }
        toast(`Заявка №${ticketId} назначена исполнителю.`);
        await refreshManagerAnalytics();
    };

    window.refreshManagerAnalytics = async function() {
        if (!connectedManager() || refreshInProgress) return;
        refreshInProgress = true;
        try {
            const [tickets, overview, departments, executors, problems, activity] = await Promise.all([
                RouteDeskAPI.getTickets(),
                RouteDeskAPI.getAnalytics(),
                RouteDeskAPI.getDepartments(),
                RouteDeskAPI.getExecutors(),
                RouteDeskAPI.getProblemInsights(),
                RouteDeskAPI.getActivity(7)
            ]);
            if (!tickets || !overview || !departments || !executors || !problems || !activity) {
                const status = document.getElementById('apiConnectionStatus');
                if (status) status.textContent = RouteDeskAPI.getLastError?.() || 'Не удалось загрузить часть аналитики.';
                return;
            }
            renderManagerOverview(overview, activity);
            renderDepartmentScores(departments);
            renderDispatchPanel(tickets, executors, departments);
            renderProblemInsights(problems);
            const status = document.getElementById('apiConnectionStatus');
            const currentUser = RouteDeskAPI.getCurrentUser();
            if (status && currentUser) {
                status.textContent = `Подключено к backend · ${currentUser.full_name} · роль: ${currentUser.role}`;
            }
        } catch (error) {
            console.error('Обновление аналитики руководителя не удалось:', error);
            const status = document.getElementById('apiConnectionStatus');
            if (status) status.textContent = 'Ошибка при обновлении аналитики руководителя.';
        } finally {
            refreshInProgress = false;
        }
    };

    const originalShowScreen = window.showScreen;
    window.showScreen = function(id) {
        originalShowScreen(id);
        if (['manager', 'departments', 'workload', 'reports'].includes(id)) {
            void window.refreshManagerAnalytics();
        }
    };

    const originalConnectBackend = window.connectBackend;
    window.connectBackend = async function() {
        await originalConnectBackend();
        await window.refreshManagerAnalytics();
    };

    window.addEventListener('DOMContentLoaded', () => {
        window.setInterval(() => void window.refreshManagerAnalytics(), 30000);
        window.setTimeout(() => void window.refreshManagerAnalytics(), 1200);
    });
})();
