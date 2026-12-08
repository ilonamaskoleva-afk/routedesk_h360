// RouteDesk API Integration Layer
// Этот скрипт подключает ваш прототип к реальному бэкенду

const API_BASE = (() => {
    const { protocol, hostname } = window.location;
    const requestedPort = new URLSearchParams(window.location.search).get('api_port');
    const apiPort = requestedPort && /^\d{1,5}$/.test(requestedPort)
        && Number(requestedPort) >= 1 && Number(requestedPort) <= 65535
        ? requestedPort
        : '8000';
    const forwardedHost = hostname.replace(/-\d+(?=\.|$)/, `-${apiPort}`);
    return forwardedHost !== hostname
        ? `${protocol}//${forwardedHost}`
        : `${protocol}//${hostname}:${apiPort}`;
})();
let authToken = localStorage.getItem('routedesk_token');
let currentUser = null;
let lastApiError = '';

// Проверка подключения к API
async function checkAPIConnection() {
    try {
        const response = await fetch(`${API_BASE}/health`);
        if (response.ok) {
            console.log('✅ RouteDesk API подключен:', API_BASE);
            return true;
        }
    } catch (error) {
        console.warn('⚠️ API недоступен:', error.message);
    }
    return false;
}

async function apiGetExecutors() {
    if (!authToken) return null;

    try {
        const response = await fetch(`${API_BASE}/api/analytics/executors`, {
            headers: { Authorization: `Bearer ${authToken}` }
        });
        if (!response.ok) throw new Error(`Ошибка загрузки скоринга исполнителей (${response.status})`);
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('Загрузка скоринга исполнителей не удалась:', error);
        return null;
    }
}

async function apiGetProblemInsights(days = 90) {
    if (!authToken) return null;

    try {
        const response = await fetch(`${API_BASE}/api/analytics/problems?days=${encodeURIComponent(days)}`, {
            headers: { Authorization: `Bearer ${authToken}` }
        });
        if (!response.ok) throw new Error(`Ошибка загрузки повторяющихся проблем (${response.status})`);
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('Загрузка повторяющихся проблем не удалась:', error);
        return null;
    }
}

async function apiResolveManagerAssistantIntent(question) {
    if (!authToken) {
        lastApiError = 'Войдите как руководитель, чтобы задать вопрос по рабочим данным.';
        return null;
    }

    try {
        const response = await fetch(`${API_BASE}/api/analytics/assistant/intent`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                Authorization: `Bearer ${authToken}`
            },
            body: JSON.stringify({ question })
        });
        if (!response.ok) {
            const body = await response.json().catch(() => ({}));
            throw new Error(body.detail || `Ошибка обработки вопроса (${response.status})`);
        }
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('Обработка вопроса помощником руководителя не удалась:', error);
        return null;
    }
}

async function apiAskManagerAssistant(question) {
    if (!authToken) {
        lastApiError = 'Войдите как руководитель, чтобы задать вопрос по рабочим данным.';
        return null;
    }

    try {
        const response = await fetch(`${API_BASE}/api/analytics/assistant/chat`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                Authorization: `Bearer ${authToken}`
            },
            body: JSON.stringify({ question })
        });
        if (!response.ok) {
            const body = await response.json().catch(() => ({}));
            throw new Error(body.detail || `Ошибка локальной LLM (${response.status})`);
        }
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('Локальная LLM помощника руководителя недоступна:', error);
        return null;
    }
}

// Авторизация
async function apiLogin(email, password) {
    lastApiError = '';
    try {
        const response = await fetch(`${API_BASE}/api/auth/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ email, password })
        });
        
        if (!response.ok) {
            const body = await response.json().catch(() => ({}));
            if (response.status === 401) throw new Error('Неверный email или пароль.');
            throw new Error(body.detail || `API вернул ошибку ${response.status}.`);
        }

        const data = await response.json();
        authToken = data.access_token;
        localStorage.setItem('routedesk_token', authToken);
        if (!await loadUserInfo()) {
            apiLogout();
            throw new Error(lastApiError || 'Не удалось загрузить профиль пользователя.');
        }
        return true;
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}. Проверьте, что порт 8000 запущен и доступен.`
            : error.message;
        console.error('Ошибка входа:', error);
        return false;
    }
}

async function apiAcceptTicket(ticketId) {
    return apiAssignTicket(ticketId);
}

// Загрузка информации о пользователе
async function loadUserInfo() {
    try {
        const response = await fetch(`${API_BASE}/api/users/me`, {
            headers: { 'Authorization': `Bearer ${authToken}` }
        });
        
        if (response.ok) {
            currentUser = await response.json();
            updateUIForRole(currentUser.role);
            return true;
        }
        lastApiError = `Не удалось загрузить профиль (HTTP ${response.status}).`;
        return false;
    } catch (error) {
        console.error('Ошибка загрузки пользователя:', error);
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}. Проверьте, что порт 8000 запущен и доступен.`
            : error.message;
        return false;
    }
}

// Обновление UI в зависимости от роли
function updateUIForRole(role) {
    const demoRole = { employee: 'emp', executor: 'exe', manager: 'mgr' }[role];
    if (demoRole && window.setDemoRole) window.setDemoRole(demoRole);
    const roleSelector = document.getElementById('roleSel');
    if (roleSelector) roleSelector.disabled = true;
    const roleLabels = { employee: 'Заявитель', executor: 'Исполнитель', manager: 'Руководитель' };
    const roleContext = document.getElementById('roleContext');
    if (roleContext) {
        roleContext.textContent = `Серверный кабинет: ${roleLabels[role] || 'Пользователь'}. Для демо-кабинетов выйдите из backend в блоке подключения.`;
    }
    const resetDemoButton = document.querySelector('button[onclick="resetDemoData()"]');
    if (resetDemoButton) resetDemoButton.hidden = true;
    const dataStatus = document.getElementById('demoStorageStatus');
    if (dataStatus) dataStatus.textContent = 'Загрузка данных из backend…';

    const userDiv = document.querySelector('.user div:last-child');
    if (userDiv && currentUser) {
        userDiv.firstChild.textContent = currentUser.full_name;
        const roleLabel = userDiv.querySelector('small');
        if (roleLabel) roleLabel.textContent = `${roleLabels[role] || 'Пользователь'} · Онлайн`;
    }

    // Скрываем/показываем элементы навигации в зависимости от роли
    const navButtons = document.querySelectorAll('#sideNav button[data-screen]');
    navButtons.forEach(btn => {
        const screen = btn.dataset.screen;
        let visible = true;
        
        if (role === 'employee') {
            visible = ['dashboard', 'create', 'requests', 'history', 'notifications', 'profile'].includes(screen);
        } else if (role === 'executor') {
            visible = ['inbox', 'executor', 'reroute', 'complete', 'notifications', 'profile'].includes(screen);
        } else if (role === 'manager') {
            visible = ['manager', 'managerAssistantScreen', 'departments', 'workload', 'ai', 'reports', 'notifications', 'profile'].includes(screen);
        }
        
        btn.style.display = visible ? '' : 'none';
    });
}

// AI-классификация через API
async function apiClassify(text) {
    lastApiError = '';
    if (!authToken) {
        lastApiError = 'Для классификации через сервер сначала войдите в систему.';
        return null;
    }

    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 30000);
    try {
        const response = await fetch(`${API_BASE}/api/classify`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${authToken}`
            },
            body: JSON.stringify({ text }),
            signal: controller.signal
        });
        
        if (!response.ok) {
            const body = await response.json().catch(() => ({}));
            const detail = body.detail;
            throw new Error(
                typeof detail === 'string'
                    ? detail
                    : detail?.message || `Backend вернул HTTP ${response.status} при классификации.`
            );
        }
        return await response.json();
    } catch (error) {
        lastApiError = error.name === 'AbortError'
            ? 'Серверная классификация не ответила за 30 секунд.'
            : error instanceof TypeError
                ? `Не удалось связаться с API по адресу ${API_BASE}.`
                : error.message;
        console.error('AI-классификация не удалась:', error);
        return null;
    } finally {
        window.clearTimeout(timeoutId);
    }
}

// Создание заявки через API
async function apiCreateTicket(description, priority, useAi = true, category = null, options = {}) {
    if (!authToken) {
        lastApiError = 'Для сохранения заявки сначала войдите в систему.';
        return null;
    }
    
    try {
        const response = await fetch(`${API_BASE}/api/tickets`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${authToken}`
            },
            body: JSON.stringify({
                description,
                priority,
                use_ai: useAi,
                category,
                source: options.source ?? null,
                quick_action_id: options.quick_action_id ?? null,
                sla_hours: options.sla_hours ?? null,
                location: options.location ?? null,
                device_id: options.device_id ?? null
            })
        });
        
        if (!response.ok) {
            const body = await response.json().catch(() => ({}));
            const detail = body.detail;
            throw new Error(
                typeof detail === 'string'
                    ? detail
                    : detail?.message || `Backend вернул HTTP ${response.status}.`
            );
        }
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('Создание заявки не удалось:', error);
        return null;
    }
}

async function apiGetQuickActions() {
    if (!authToken) {
        lastApiError = 'Войдите в систему, чтобы загрузить быстрые действия.';
        return null;
    }
    try {
        const response = await fetch(`${API_BASE}/api/v1/quick-actions`, {
            headers: { Authorization: `Bearer ${authToken}` }
        });
        if (!response.ok) throw new Error(`Ошибка загрузки быстрых действий (${response.status}).`);
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('Загрузка быстрых действий не удалась:', error);
        return null;
    }
}

async function apiGetQuickAction(actionId) {
    if (!authToken) {
        lastApiError = 'Войдите в систему, чтобы загрузить шаблон.';
        return null;
    }
    try {
        const response = await fetch(`${API_BASE}/api/v1/quick-actions/${encodeURIComponent(actionId)}`, {
            headers: { Authorization: `Bearer ${authToken}` }
        });
        if (!response.ok) throw new Error(`Ошибка загрузки шаблона (${response.status}).`);
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('Загрузка шаблона быстрого действия не удалась:', error);
        return null;
    }
}

async function apiGetReference(referenceType) {
    if (!authToken) return null;
    try {
        const response = await fetch(`${API_BASE}/api/v1/references/${encodeURIComponent(referenceType)}`, {
            headers: { Authorization: `Bearer ${authToken}` }
        });
        if (!response.ok) throw new Error(`Ошибка загрузки справочника (${response.status}).`);
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('Загрузка справочника не удалась:', error);
        return null;
    }
}

// Загрузка заявок пользователя
async function apiGetTickets() {
    if (!authToken) {
        lastApiError = 'Для загрузки заявок сначала войдите в систему.';
        return null;
    }
    
    try {
        const response = await fetch(`${API_BASE}/api/tickets`, {
            headers: { 'Authorization': `Bearer ${authToken}` }
        });
        
        if (!response.ok) throw new Error(`Backend вернул HTTP ${response.status} при загрузке заявок.`);
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('Загрузка заявок не удалась:', error);
        return null;
    }
}

// Принятие заявки исполнителем
async function apiAssignTicket(ticketId, assigneeId = null) {
    if (!authToken) return false;
    
    try {
        const response = await fetch(`${API_BASE}/api/tickets/${ticketId}/assign`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${authToken}`
            },
            body: JSON.stringify({
                reason: assigneeId === null ? 'Принята в работу' : 'Назначена руководителем',
                assignee_id: assigneeId
            })
        });
        
        return response.ok;
    } catch (error) {
        console.error('Принятие заявки не удалось:', error);
        return false;
    }
}

// Перенаправление заявки
async function apiRerouteTicket(ticketId, category, reason) {
    if (!authToken) return false;
    
    try {
        const response = await fetch(`${API_BASE}/api/tickets/${ticketId}/reroute`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${authToken}`
            },
            body: JSON.stringify({ category, reason })
        });
        
        return response.ok;
    } catch (error) {
        console.error('Перенаправление не удалось:', error);
        return false;
    }
}

// Завершение заявки
async function apiResolveTicket(ticketId, comment) {
    if (!authToken) return false;
    
    try {
        const response = await fetch(`${API_BASE}/api/tickets/${ticketId}/resolve`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${authToken}`
            },
            body: JSON.stringify({ reason: comment })
        });
        
        return response.ok;
    } catch (error) {
        console.error('Завершение заявки не удалось:', error);
        return false;
    }
}

// Аналитика для менеджера
async function apiGetAnalytics() {
    if (!authToken) return null;
    
    try {
        const response = await fetch(`${API_BASE}/api/analytics/overview`, {
            headers: { 'Authorization': `Bearer ${authToken}` }
        });
        
        if (!response.ok) throw new Error('Ошибка загрузки аналитики');
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('Загрузка аналитики не удалась:', error);
        return null;
    }
}

async function apiGetDepartments() {
    if (!authToken) return null;

    try {
        const response = await fetch(`${API_BASE}/api/analytics/departments`, {
            headers: { Authorization: 'Bearer ' + authToken }
        });
        if (!response.ok) throw new Error(`Ошибка загрузки подразделений (${response.status})`);
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('Загрузка аналитики подразделений не удалась:', error);
        return null;
    }
}

async function apiGetActivity(days = 7) {
    if (!authToken) return null;

    try {
        const response = await fetch(`${API_BASE}/api/analytics/activity?days=${encodeURIComponent(days)}`, {
            headers: { Authorization: 'Bearer ' + authToken }
        });
        if (!response.ok) throw new Error(`Ошибка загрузки динамики (${response.status})`);
        return await response.json();
    } catch (error) {
        console.error('Загрузка динамики не удалась:', error);
        return null;
    }
}

async function apiGetNotifications(unreadOnly = false) {
    if (!authToken) {
        lastApiError = 'Для просмотра уведомлений сначала войдите в систему.';
        return null;
    }

    try {
        const query = unreadOnly ? '?unread_only=true' : '';
        const response = await fetch(`${API_BASE}/api/notifications${query}`, {
            headers: { Authorization: `Bearer ${authToken}` }
        });
        if (!response.ok) throw new Error(`Backend вернул HTTP ${response.status} при загрузке уведомлений.`);
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('Загрузка уведомлений не удалась:', error);
        return null;
    }
}

async function apiMarkNotificationRead(notificationId) {
    if (!authToken) {
        lastApiError = 'Для изменения уведомления сначала войдите в систему.';
        return null;
    }

    try {
        const response = await fetch(`${API_BASE}/api/notifications/${encodeURIComponent(notificationId)}/read`, {
            method: 'POST',
            headers: { Authorization: `Bearer ${authToken}` }
        });
        if (!response.ok) throw new Error(`Backend вернул HTTP ${response.status} при обновлении уведомления.`);
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('Обновление уведомления не удалось:', error);
        return null;
    }
}

function apiLogout() {
    authToken = null;
    currentUser = null;
    localStorage.removeItem('routedesk_token');
    const roleSelector = document.getElementById('roleSel');
    if (roleSelector) roleSelector.disabled = false;
    const roleContext = document.getElementById('roleContext');
    if (roleContext) roleContext.textContent = 'Демо-кабинеты доступны без входа. Заявки могут подавать студенты, сотрудники и гости.';
    const resetDemoButton = document.querySelector('button[onclick="resetDemoData()"]');
    if (resetDemoButton) resetDemoButton.hidden = false;
    const dataStatus = document.getElementById('demoStorageStatus');
    if (dataStatus) dataStatus.textContent = 'Демо-данные · сохраняются в этом браузере';
}

async function restoreSavedSession() {
    const apiConnected = await checkAPIConnection();
    const status = document.getElementById('apiConnectionStatus');

    if (!apiConnected) {
        if (status) {
            status.textContent = authToken
                ? 'Backend недоступен. Сохранённая сессия не удалена; временно доступен локальный режим.'
                : 'Backend недоступен. Используется локальная модель и демо-сохранение.';
        }
        await window.loadQuickActions?.();
        return;
    }

    if (authToken) {
        if (status) status.textContent = 'Проверяю сохранённую сессию…';
        if (!await loadUserInfo()) {
            apiLogout();
            if (status) status.textContent = 'Сессия истекла. Войдите снова, чтобы использовать серверную модель и сохранять заявки.';
            await window.loadQuickActions?.();
            return;
        }
        const user = currentUser;
        if (status) status.textContent = `Подключено к backend · ${user.full_name} · роль: ${user.role}`;
        await Promise.all([
            window.refreshServerTickets?.(),
            window.refreshServerNotifications?.(),
            window.refreshEmployeeDashboard?.(),
            window.loadQuickActions?.()
        ]);
        console.log('🔗 Интеграция с API активна');
        return;
    }

    if (status) status.textContent = 'API доступен. Войдите, чтобы использовать серверную модель ai-forever/sbert_large_nlu_ru и сохранять заявки.';
    await window.loadQuickActions?.();
    console.log('💻 Работа в демо-режиме (без входа)');
}

if (document.readyState === 'complete') {
    window.setTimeout(() => void restoreSavedSession(), 0);
} else {
    window.addEventListener('load', () => void restoreSavedSession(), { once: true });
}

// Экспортируем функции для использования в основном скрипте
window.RouteDeskAPI = {
    login: apiLogin,
    classify: apiClassify,
    createTicket: apiCreateTicket,
    getQuickActions: apiGetQuickActions,
    getQuickAction: apiGetQuickAction,
    getReference: apiGetReference,
    getTickets: apiGetTickets,
    acceptTicket: apiAcceptTicket,
    assignTicket: apiAssignTicket,
    rerouteTicket: apiRerouteTicket,
    resolveTicket: apiResolveTicket,
    getAnalytics: apiGetAnalytics,
    getDepartments: apiGetDepartments,
    getActivity: apiGetActivity,
    getExecutors: apiGetExecutors,
    getProblemInsights: apiGetProblemInsights,
    resolveManagerAssistantIntent: apiResolveManagerAssistantIntent,
    askManagerAssistant: apiAskManagerAssistant,
    getNotifications: apiGetNotifications,
    markNotificationRead: apiMarkNotificationRead,
    getCurrentUser: () => currentUser,
    getLastError: () => lastApiError,
    logout: apiLogout,
    isConnected: () => !!authToken && !!currentUser
};
