// RouteDesk API Integration Layer
// Этот скрипт подключает ваш прототип к реальному бэкенду

const API_BASE = (() => {
    const { protocol, hostname } = window.location;
    const forwardedHost = hostname.replace(/-\d+(?=\.|$)/, '-8000');
    return forwardedHost !== hostname
        ? `${protocol}//${forwardedHost}`
        : `${protocol}//${hostname}:8000`;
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

    const userDiv = document.querySelector('.user div:last-child');
    if (userDiv && currentUser) {
        userDiv.firstChild.textContent = currentUser.full_name;
        const roleLabel = userDiv.querySelector('small');
        if (roleLabel) roleLabel.textContent = `${role} · Онлайн`;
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
            visible = ['manager', 'departments', 'workload', 'ai', 'reports', 'notifications', 'profile'].includes(screen);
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

    try {
        const response = await fetch(`${API_BASE}/api/classify`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${authToken}`
            },
            body: JSON.stringify({ text })
        });
        
        if (!response.ok) {
            const body = await response.json().catch(() => ({}));
            throw new Error(body.detail || `Backend вернул HTTP ${response.status} при классификации.`);
        }
        return await response.json();
    } catch (error) {
        lastApiError = error instanceof TypeError
            ? `Не удалось связаться с API по адресу ${API_BASE}.`
            : error.message;
        console.error('AI-классификация не удалась:', error);
        return null;
    }
}

// Создание заявки через API
async function apiCreateTicket(description, priority, useAi = true, category = null) {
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
            body: JSON.stringify({ description, priority, use_ai: useAi, category })
        });
        
        if (!response.ok) {
            const body = await response.json().catch(() => ({}));
            throw new Error(body.detail || `Backend вернул HTTP ${response.status}.`);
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
}

// Инициализация при загрузке страницы
window.addEventListener('DOMContentLoaded', async () => {
    const apiConnected = await checkAPIConnection();
    
    if (apiConnected && authToken) {
        await loadUserInfo();
        console.log('🔗 Интеграция с API активна');
    } else {
        console.log('💻 Работа в демо-режиме (без API)');
    }
});

// Экспортируем функции для использования в основном скрипте
window.RouteDeskAPI = {
    login: apiLogin,
    classify: apiClassify,
    createTicket: apiCreateTicket,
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
    getNotifications: apiGetNotifications,
    markNotificationRead: apiMarkNotificationRead,
    getCurrentUser: () => currentUser,
    getLastError: () => lastApiError,
    logout: apiLogout,
    isConnected: () => !!authToken
};
