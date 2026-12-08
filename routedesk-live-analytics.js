(() => {
    let refreshInProgress = false;
    let employeeDashboardRefreshInProgress = false;
    const escape = value => escapeHtml(String(value ?? ''));
    const serviceLabel = ticket =>
        window.serviceTypeFor?.(ticket.category, ticket.description, ticket.service_type) ||
        ticket.service_type ||
        ticket.category ||
        'Без категории';
    const formatHours = value => value == null ? '—' : `${Number(value).toFixed(1)} ч`;
    const connectedEmployee = () =>
        RouteDeskAPI.isConnected() && RouteDeskAPI.getCurrentUser()?.role === 'employee';
    const connectedManager = () =>
        RouteDeskAPI.isConnected() && RouteDeskAPI.getCurrentUser()?.role === 'manager';
    const connectedExecutor = () =>
        RouteDeskAPI.isConnected() && RouteDeskAPI.getCurrentUser()?.role === 'executor';
    const demoExecutorProfiles = [
        { name: 'Демо Алексей Ветров', active: 4, closed: 8, hours: 3.2 },
        { name: 'Демо Марина Ланская', active: 1, closed: 7, hours: 2.4 },
        { name: 'Демо Денис Светлов', active: 2, closed: 12, hours: 4.1 },
        { name: 'Демо Анна Озерова', active: 3, closed: 10, hours: 2.1 },
        { name: 'Демо Исполнитель', active: 5, closed: 6, hours: 3.5 }
    ];
    let demoHandoffStage = 'idle';
    let demoHandoffTimer = null;

    function renderDemoDistributionScenario(id, showControls = false) {
        const maxActive = Math.max(...demoExecutorProfiles.map(profile => profile.active));
        const maxClosed = Math.max(...demoExecutorProfiles.map(profile => profile.closed));
        const fastestHours = Math.min(...demoExecutorProfiles.map(profile => profile.hours));
        const recommendation = demoExecutorProfiles
            .map(profile => ({
                ...profile,
                recommendationFactor:
                    0.5 * 100 * (1 - profile.active / maxActive) +
                    0.3 * 100 * profile.closed / maxClosed +
                    0.2 * 100 * fastestHours / profile.hours
            }))
            .sort((a, b) =>
                b.recommendationFactor - a.recommendationFactor ||
                a.active - b.active ||
                a.name.localeCompare(b.name, 'ru')
            )[0];
        const rows = demoExecutorProfiles
            .slice()
            .sort((a, b) => a.name.localeCompare(b.name, 'ru'))
            .map(profile => `<tr><td>${escape(profile.name)}${profile.name === recommendation.name ? ' <span class="pill">Пример рекомендации</span>' : ''}</td>
                <td>${profile.active}</td><td>${profile.closed}</td><td>${formatHours(profile.hours)}</td></tr>`)
            .join('');
        return `<div class="card" id="${id}" style="margin-top:16px">
            <div class="row"><h3>Как работает рекомендация · пример</h3><span class="pill orange">Демо</span></div>
            <p class="small muted">Пример показывает факторы выбора и не меняет реальные назначения.</p>
            <div class="table-wrap"><table class="table"><thead><tr><th>Исполнитель</th><th>Активных</th><th>Закрыто за 30 дней</th><th>Среднее время решения</th></tr></thead>
                <tbody>${rows}</tbody></table></div>
            <p class="small"><b>Рекомендация: ${escape(recommendation.name)}</b>. Учитываются нагрузка, закрытия за 30 дней и среднее время решения — это не рейтинг сотрудника.</p>
            ${showControls ? '<div class="row"><button class="primary" disabled>Подтвердить назначение</button><label class="small"><input type="checkbox" disabled> Автоназначать при высокой уверенности <span class="pill orange">В пилоте</span></label></div><p class="small muted">В демо без backend действия не выполняются.</p>' : ''}
        </div>`;
    }

    function renderDemoTeamVisualization() {
        const maxActive = Math.max(5, ...demoExecutorProfiles.map(profile => profile.active));
        return `<div class="card" style="margin-top:16px">
            <div class="row"><h3>Загрузка команды</h3><span class="pill">активные заявки</span></div>
            <div class="executor-team-grid">${demoExecutorProfiles.map((profile, index) => {
                const load = Math.round(profile.active / maxActive * 100);
                const state = load >= 80 ? 'Высокая' : load >= 45 ? 'Средняя' : 'Есть ресурс';
                return `<div class="executor-team-row"><span>${escape(profile.name)}</span><div class="assistant-viz-track" role="img" aria-label="${load}% условной загрузки"><i style="width:${load}%;${load >= 80 ? 'background:#e5a33b' : ''}"></i></div><b>${profile.active} · ${state}</b></div>`;
            }).join('')}</div>
            <p class="small muted">Для иллюстрации относительной загрузки; это не норматив и не рейтинг.</p>
        </div>`;
    }

    function renderDemoHandoffPanel() {
        const primary = demoExecutorProfiles[0];
        const backup = demoExecutorProfiles.slice(1).sort((a, b) => a.active - b.active)[0];
        const next = demoExecutorProfiles
            .filter(profile => profile !== primary && profile !== backup)
            .sort((a, b) => a.active - b.active)[0];
        const stages = [
            ['Назначение', 'Исполнитель 1 получает заявку'],
            ['Первый тайм-аут', 'Нет подтверждения — передача исполнителю 2'],
            ['Повторное ожидание', 'Система ждёт ответа исполнителя 2'],
            ['Эскалация', 'Если ответа нет — следующему доступному']
        ];
        const activeIndex = { idle: 0, assigned: 0, missed: 1, reassigned: 2, rerouted: 3 }[demoHandoffStage] ?? 0;
        const stageClass = index => demoHandoffStage === 'rerouted' || index < activeIndex
            ? 'done'
            : index === activeIndex ? 'active' : '';
        const message = {
            idle: `Новая заявка направлена ${primary.name}: сейчас у него ${primary.active} активных. Если подтверждения нет — сработает передача следующему доступному исполнителю.`,
            assigned: `Назначено ${primary.name}. Идёт ускоренный отсчёт ожидания подтверждения…`,
            missed: `Подтверждения от ${primary.name} нет. Заявка передана ${backup.name}; ждём подтверждения.`,
            reassigned: `${backup.name} не подтвердил заявку. Выбираем следующего доступного исполнителя по нагрузке.`,
            rerouted: `Передано ${next.name} (${next.active} активные заявки). Предыдущие исполнители уведомлены, цепочка передачи фиксируется в истории.`
        }[demoHandoffStage];
        const busy = ['assigned', 'missed', 'reassigned'].includes(demoHandoffStage);
        return `<div class="card executor-handoff-card" data-demo-handoff-panel data-stage="${demoHandoffStage}" style="margin-top:16px">
            <div class="row"><h3>Автопередача, если исполнитель не ответил</h3></div>
            <p class="small muted">Если исполнитель занят или не подтвердил заявку, система ждёт тайм-аут, затем выбирает следующего по текущей нагрузке.</p>
            <div class="executor-handoff-route" aria-label="Пример маршрута между исполнителями">
                <div class="executor-handoff-person"><b>1 · ${escape(primary.name)}</b><span>${primary.active} активных · высокая нагрузка</span></div>
                <span class="executor-handoff-arrow" aria-hidden="true">›</span>
                <div class="executor-handoff-person"><b>2 · ${escape(backup.name)}</b><span>${backup.active} активная · есть ресурс</span></div>
                <span class="executor-handoff-arrow" aria-hidden="true">›</span>
                <div class="executor-handoff-person"><b>3 · ${escape(next.name)}</b><span>${next.active} активные · следующий в цепочке</span></div>
            </div>
            <div class="executor-handoff-steps">${stages.map(([title, detail], index) =>
                `<div class="executor-handoff-step ${stageClass(index)}"><b>${title}</b>${detail}</div>`
            ).join('')}</div>
            <div class="executor-handoff-status" role="status" aria-live="polite">${escape(message)}</div>
            <div class="executor-handoff-controls"><span class="small muted">Тайм-аут в примере — 30 минут; здесь он ускорен</span>
                <button type="button" class="primary" data-demo-handoff-trigger ${busy ? 'disabled' : ''}>${busy ? 'Передача выполняется…' : demoHandoffStage === 'rerouted' ? 'Повторить сценарий' : 'Запустить сценарий'}</button>
            </div>
            <p class="small muted" style="margin:12px 0 0">Пробный запуск не меняет заявки или назначения в backend.</p>
        </div>`;
    }

    function runDemoHandoff() {
        if (['assigned', 'missed', 'reassigned'].includes(demoHandoffStage)) return;
        if (demoHandoffTimer) clearTimeout(demoHandoffTimer);
        demoHandoffStage = 'assigned';
        renderDemoExecutorScreen();
        demoHandoffTimer = setTimeout(() => {
            demoHandoffStage = 'missed';
            renderDemoExecutorScreen();
            demoHandoffTimer = setTimeout(() => {
                demoHandoffStage = 'reassigned';
                renderDemoExecutorScreen();
                demoHandoffTimer = setTimeout(() => {
                    demoHandoffStage = 'rerouted';
                    renderDemoExecutorScreen();
                    demoHandoffTimer = null;
                }, 1200);
            }, 900);
        }, 1400);
    }

    document.addEventListener('click', event => {
        if (event.target.closest('[data-demo-handoff-trigger]')) runDemoHandoff();
    });

    function renderDemoExecutorScreen() {
        if (RouteDeskAPI.isConnected() || document.getElementById('roleSel')?.value !== 'exe') return;
        const sample = demoExecutorProfiles[0];
        const stats = document.getElementById('demoExecutorFactors');
        if (stats) stats.remove();
        document.getElementById('inbox').insertAdjacentHTML('beforeend', `<div class="card" id="demoExecutorFactors">
            <div class="row"><h3>Рабочие показатели · ${escape(sample.name)}</h3><span class="pill orange">Пример</span></div>
            <div class="assistant-viz-grid">
                <div class="assistant-viz-metric"><span class="small muted">Активно</span><strong>${sample.active}</strong><span class="small muted">заявки в работе</span></div>
                <div class="assistant-viz-metric"><span class="small muted">Закрыто</span><strong>${sample.closed}</strong><span class="small muted">за 30 дней</span></div>
                <div class="assistant-viz-metric"><span class="small muted">Среднее решение</span><strong>${formatHours(sample.hours)}</strong><span class="small muted">за 30 дней</span></div>
            </div>
            <p class="small">Компетенции <span class="pill orange">В пилоте</span> · график доступности <span class="pill orange">В пилоте</span></p>
        </div>`);
        const queueCard = document.querySelector('#inbox .grid.two > .card:last-child');
        const queueCount = queueCard?.querySelector('.kpi strong')?.textContent ?? '0';
        if (queueCard) {
            queueCard.innerHTML = `<h3>Заявки в этой очереди</h3>
                <div class="kpi"><strong>${escape(queueCount)}</strong><span class="muted small">в работе по этому списку</span></div>
                <p class="small muted">Это счётчик текущей очереди. Сравнение загрузки команды и показатели за 30 дней показаны отдельно ниже.</p>`;
        }
        ['inbox', 'executor'].forEach(screenId => {
            const screen = document.getElementById(screenId);
            const scenarioId = `demoExecutorScenario${screenId}`;
            document.getElementById(scenarioId)?.remove();
            screen.insertAdjacentHTML('beforeend', renderDemoDistributionScenario(scenarioId));
        });
        document.getElementById('demoExecutorTeam')?.remove();
        document.getElementById('demoExecutorHandoff')?.remove();
        document.getElementById('inbox').insertAdjacentHTML(
            'beforeend',
            renderDemoTeamVisualization().replace('class="card" style="margin-top:16px"', 'class="card" id="demoExecutorTeam" style="margin-top:16px"') +
            renderDemoHandoffPanel().replace('data-demo-handoff-panel', 'id="demoExecutorHandoff" data-demo-handoff-panel')
        );
    }

    function renderDemoManagerScreen() {
        if (RouteDeskAPI.isConnected() || document.getElementById('roleSel')?.value !== 'mgr') return;
        const workload = document.getElementById('workload');
        let panel = document.getElementById('demoManagerDispatchPanel');
        if (!panel) {
            panel = document.createElement('div');
            panel.id = 'demoManagerDispatchPanel';
            panel.style.marginTop = '16px';
            workload.appendChild(panel);
        }
        panel.innerHTML = renderDemoDistributionScenario('demoManagerScenario', true);
    }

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

    function renderActivityChart(activity, selector = '#manager svg.chart') {
        const chart = document.querySelector(selector);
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

    function renderEmployeeDashboard(tickets, overview, activity) {
        const cards = document.querySelectorAll('#dashboard .kpi');
        const values = [
            overview.total_tickets,
            overview.resolved_tickets,
            overview.reroute_events,
            formatHours(overview.average_resolution_hours)
        ];
        const labels = ['Всего заявок', 'Решено', 'Перенаправлений', 'Среднее время решения'];
        cards.forEach((card, index) => {
            const value = card.querySelector('strong');
            const label = card.querySelector('.small');
            if (value) value.textContent = values[index] ?? '—';
            if (label) label.textContent = labels[index] ?? '';
        });

        renderActivityChart(activity, '#dashboard svg.chart');

        const categoryOrder = [
            { key: 'IT', label: 'IT', color: '#5638dc' },
            { key: 'AHO', label: 'АХО', color: '#4389f5' },
            { key: 'HR', label: 'Кадры', color: '#f7b24b' },
            { key: 'ACCOUNTING', label: 'Бухгалтерия', color: '#e88cae' },
            { key: 'EDUCATION', label: 'Учебный отдел', color: '#8ac9d0' }
        ];
        const categoryAliases = new Map([
            ['IT', 'IT'],
            ['AHO', 'AHO'],
            ['АХО', 'AHO'],
            ['HR', 'HR'],
            ['КАДРЫ', 'HR'],
            ['ACCOUNTING', 'ACCOUNTING'],
            ['БУХГАЛТЕРИЯ', 'ACCOUNTING'],
            ['EDUCATION', 'EDUCATION'],
            ['УЧЕБНЫЙ ОТДЕЛ', 'EDUCATION']
        ]);
        const counts = new Map(categoryOrder.map(category => [category.key, 0]));
        const otherCategories = new Map();
        tickets.forEach(ticket => {
            const rawCategory = String(ticket.category ?? '').trim();
            const key = categoryAliases.get(rawCategory.toUpperCase());
            if (key) {
                counts.set(key, counts.get(key) + 1);
            } else {
                const label = rawCategory || 'Без категории';
                otherCategories.set(label, (otherCategories.get(label) || 0) + 1);
            }
        });
        const distribution = [
            ...categoryOrder
                .filter(category => counts.get(category.key) > 0)
                .map(category => ({ label: category.label, color: category.color, count: counts.get(category.key) })),
            ...Array.from(otherCategories, ([label, count]) => ({ label, color: '#a7a5b8', count }))
        ];
        const categoryTotal = tickets.length;
        const donut = document.querySelector('#dashboard .donut');
        if (donut) {
            let angle = 0;
            const segments = distribution.map(category => {
                const start = angle;
                angle += categoryTotal ? category.count / categoryTotal * 360 : 0;
                return `${category.color} ${start}deg ${angle}deg`;
            });
            donut.dataset.total = String(tickets.length);
            donut.style.background = categoryTotal
                ? `conic-gradient(${segments.join(', ')})`
                : 'conic-gradient(#e9e9f2 0deg 360deg)';
        }
        const legend = document.querySelector('#dashboard .legend');
        if (legend) {
            legend.innerHTML = distribution.map(category =>
                `<span><i class="dot" style="background:${category.color}"></i>${escape(category.label)} <b>${categoryTotal ? Math.round(category.count / categoryTotal * 100) : 0}%</b></span>`
            ).join('') || '<span class="muted small">Пока нет заявок для распределения</span>';
        }

        const statusLabels = {
            new: 'Новая',
            assigned: 'Назначена',
            in_progress: 'В работе',
            resolved: 'Решена'
        };
        const recent = document.getElementById('recentList');
        if (recent) {
            recent.innerHTML = tickets.slice()
                .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
                .slice(0, 5)
                .map(ticket => `<div class="ticket"><div class="ticket-icon">▣</div><div style="flex:1">
                    <b>${escape(ticket.description)}</b><p>№${Number(ticket.id)} · ${escape(serviceLabel(ticket))} · ${new Date(ticket.created_at).toLocaleString('ru-RU')}</p>
                    </div><span class="pill">${escape(statusLabels[ticket.status] || ticket.status || 'Статус не указан')}</span></div>`)
                .join('') || '<p class="small muted">Заявок пока нет.</p>';
        }
        const dataStatus = document.getElementById('demoStorageStatus');
        if (dataStatus) {
            dataStatus.textContent = `Данные загружены из backend · обновлено ${new Date().toLocaleTimeString('ru-RU')}`;
        }
    }

    function clearEmployeeDashboard(message) {
        document.querySelectorAll('#dashboard .kpi strong').forEach(value => {
            value.textContent = '—';
        });
        const chart = document.querySelector('#dashboard svg.chart');
        if (chart) chart.innerHTML = `<text x="300" y="105" text-anchor="middle" fill="#7b80a6">${escape(message)}</text>`;
        const donut = document.querySelector('#dashboard .donut');
        if (donut) {
            donut.dataset.total = '—';
            donut.style.background = 'conic-gradient(#e9e9f2 0deg 360deg)';
        }
        const legend = document.querySelector('#dashboard .legend');
        if (legend) legend.innerHTML = `<span class="muted small">${escape(message)}</span>`;
        const recent = document.getElementById('recentList');
        if (recent) recent.innerHTML = `<p class="small muted">${escape(message)}</p>`;
    }

    window.refreshEmployeeDashboard = async function() {
        if (!connectedEmployee() || employeeDashboardRefreshInProgress) return;
        employeeDashboardRefreshInProgress = true;
        try {
            const [tickets, overview, activity] = await Promise.all([
                RouteDeskAPI.getTickets(),
                RouteDeskAPI.getAnalytics(),
                RouteDeskAPI.getActivity(7)
            ]);
            if (!Array.isArray(tickets) || !overview || !Array.isArray(activity)) {
                const message = RouteDeskAPI.getLastError?.() || 'Не удалось загрузить данные из backend.';
                clearEmployeeDashboard(message);
                const status = document.getElementById('demoStorageStatus');
                if (status) status.textContent = message;
                return false;
            }
            renderEmployeeDashboard(tickets, overview, activity);
            return true;
        } catch (error) {
            console.error('Обновление главной страницы сотрудника не удалось:', error);
            const status = document.getElementById('demoStorageStatus');
            const message = 'Ошибка при загрузке данных из backend.';
            if (status) status.textContent = message;
            clearEmployeeDashboard(message);
            return false;
        } finally {
            employeeDashboardRefreshInProgress = false;
        }
    };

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
        const demoBadge = '<span class="pill orange">В пилоте</span>';
        const factorSummary = worker => `Активная нагрузка: ${Number(worker.active_tickets) || 0} · закрыто за 30 дней: ${Number(worker.completed_last_30_days) || 0} · среднее время решения за 30 дней: ${formatHours(worker.average_resolution_hours)}`;
        panel.innerHTML = `<div class="card"><h3>Факторы рекомендации назначения</h3>
            <p class="small muted">Учитываются нагрузка, закрытия за 30 дней и время решения. Это не рейтинг людей и не оценка качества сотрудника. Имена с пометкой «Демо» — синтетические.</p>
            ${executors.slice().sort((a, b) => a.executor.localeCompare(b.executor, 'ru')).map(worker =>
                `<div class="ticket"><div style="flex:1"><b>${escape(worker.executor)}</b>
                    <p>${escape(worker.department || 'Без подразделения')} · ${factorSummary(worker)}</p>
                    <p class="small">Компетенции ${demoBadge} · график доступности ${demoBadge}</p></div></div>`
            ).join('') || '<p class="muted small">Исполнители не настроены.</p>'}
            </div><div class="card"><h3>Рекомендация назначения</h3>
            <p class="small muted">Заявка остаётся в очереди, пока руководитель не подтвердит назначение.</p>
            <label class="small"><input type="checkbox" disabled> Автоназначать при высокой уверенности ${demoBadge}</label>
            ${queue.map(ticket => {
                const recommendation = ticket.recommended_assignee;
                return `<div class="ticket"><div style="flex:1"><b>№${Number(ticket.id)} · ${escape(serviceLabel(ticket))}</b>
                    <p>${escape(ticket.description)}</p>
                    <p>${recommendation
                        ? `Рекомендация: ${escape(recommendation.executor)} · ${factorSummary(recommendation)}`
                        : 'В этом подразделении нет доступных исполнителей.'}</p></div>
                    ${recommendation ? `<button class="primary" onclick="confirmRecommendedAssignment(${Number(ticket.id)},${Number(recommendation.executor_id)})">Подтвердить назначение</button>` : ''}
                    </div>`;
            }).join('') || '<p class="muted small">Нет новых заявок для назначения.</p>'}
            </div>`;
        panel.insertAdjacentHTML('beforeend', renderDemoDistributionScenario('managerDemoAssignmentScenario'));
    }

    window.refreshExecutorAnalytics = async function() {
        if (!connectedExecutor()) return;
        const panelId = 'executorRecommendationFactors';
        let panel = document.getElementById(panelId);
        if (!panel) {
            panel = document.createElement('div');
            panel.id = panelId;
            panel.className = 'card';
            panel.style.marginTop = '16px';
            document.getElementById('inbox').appendChild(panel);
        }
        try {
            const [executors, currentUser] = await Promise.all([
                RouteDeskAPI.getExecutors(),
                Promise.resolve(RouteDeskAPI.getCurrentUser())
            ]);
            const ownMetrics = executors?.find(worker => worker.executor_id === currentUser?.id);
            panel.innerHTML = `<h3>Мои рабочие показатели</h3>
                <p class="small muted">Факторы распределения, а не рейтинг сотрудника.</p>
                ${ownMetrics
                    ? `<div class="assistant-viz-grid">
                        <div class="assistant-viz-metric"><span class="small muted">Активно</span><strong>${Number(ownMetrics.active_tickets) || 0}</strong><span class="small muted">заявки в работе</span></div>
                        <div class="assistant-viz-metric"><span class="small muted">Закрыто</span><strong>${Number(ownMetrics.completed_last_30_days) || 0}</strong><span class="small muted">за 30 дней</span></div>
                        <div class="assistant-viz-metric"><span class="small muted">Среднее решение</span><strong>${formatHours(ownMetrics.average_resolution_hours)}</strong><span class="small muted">за 30 дней</span></div>
                    </div>`
                    : `<p class="small muted">${escape(RouteDeskAPI.getLastError?.() || 'Показатели пока недоступны.')}</p>`}
                <p class="small">Компетенции <span class="pill orange">В пилоте</span> · график доступности <span class="pill orange">В пилоте</span></p>
                <p class="small muted">Показаны только ваши показатели. Доступ к данным команды и передача заявки настраиваются руководителем.</p>`;
            const previousScenario = document.getElementById('executorDemoAssignmentScenario');
            if (previousScenario) previousScenario.remove();
            document.getElementById('demoExecutorTeam')?.remove();
            document.getElementById('demoExecutorHandoff')?.remove();
        } catch (error) {
            console.error('Загрузка показателей исполнителя не удалась:', error);
            panel.innerHTML = '<h3>Мои рабочие показатели</h3><p class="small muted">Не удалось загрузить показатели. Попробуйте обновить экран.</p>';
        }
    };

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
        window.setManagerAssistantLoading?.();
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
                const error = RouteDeskAPI.getLastError?.() || 'Не удалось загрузить часть аналитики.';
                if (status) status.textContent = error;
                window.setManagerAssistantUnavailable?.(error);
                return;
            }
            renderManagerOverview(overview, activity);
            renderDepartmentScores(departments);
            renderDispatchPanel(tickets, executors, departments);
            renderProblemInsights(problems);
            window.updateManagerAssistantData?.({
                tickets,
                overview,
                departments,
                executors,
                problems,
                activity
            });
            const status = document.getElementById('apiConnectionStatus');
            const currentUser = RouteDeskAPI.getCurrentUser();
            if (status && currentUser) {
                status.textContent = `Подключено к backend · ${currentUser.full_name} · роль: ${currentUser.role}`;
            }
        } catch (error) {
            console.error('Обновление аналитики руководителя не удалось:', error);
            window.setManagerAssistantUnavailable?.('Не удалось получить фактические данные backend.');
            const status = document.getElementById('apiConnectionStatus');
            if (status) status.textContent = 'Ошибка при обновлении аналитики руководителя.';
        } finally {
            refreshInProgress = false;
        }
    };

    const originalShowScreen = window.showScreen;
    window.showScreen = function(id) {
        originalShowScreen(id);
        window.refreshDemoManagerOverview?.();
        if (id === 'dashboard' && connectedEmployee()) {
            void window.refreshEmployeeDashboard();
        }
        if (['manager', 'managerAssistantScreen', 'departments', 'workload', 'reports', 'ai'].includes(id)) {
            if (connectedManager()) void window.refreshManagerAnalytics();
            else if (id === 'workload') renderDemoManagerScreen();
        }
        if (id === 'inbox' || id === 'executor') {
            if (connectedExecutor()) void window.refreshExecutorAnalytics();
            else renderDemoExecutorScreen();
        }
    };

    const originalConnectBackend = window.connectBackend;
    window.connectBackend = async function() {
        await originalConnectBackend();
        await window.refreshEmployeeDashboard();
        await window.refreshManagerAnalytics();
    };

    window.addEventListener('DOMContentLoaded', () => {
        window.setInterval(() => void window.refreshEmployeeDashboard(), 30000);
        window.setInterval(() => void window.refreshManagerAnalytics(), 30000);
        window.setInterval(() => void window.refreshExecutorAnalytics(), 30000);
        window.setTimeout(() => void window.refreshEmployeeDashboard(), 1200);
        window.setTimeout(() => void window.refreshManagerAnalytics(), 1200);
        window.setTimeout(() => void window.refreshExecutorAnalytics(), 1200);
    });
})();
