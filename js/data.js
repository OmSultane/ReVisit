/**
 * Digital Content Organizer (DigitalVault)
 * REST API Data Store & Service Layer
 * 
 * Directly connected to Django REST Framework backend & SQLite database.
 * No hardcoded or dummy items. All content and categories reflect actual database records.
 */

const AUTH_TOKEN_KEY = 'dv_auth_token';
const USER_CACHE_KEY = 'dv_current_user';

class ContentDataStore {
  constructor() {
    this.categories = [];
    this.items = [];
    this.tasks = [];
    this.listeners = [];
    this.token = localStorage.getItem(AUTH_TOKEN_KEY) || '';
    try {
      const cachedUser = localStorage.getItem(USER_CACHE_KEY);
      this.currentUser = cachedUser ? JSON.parse(cachedUser) : null;
    } catch (e) {
      this.currentUser = null;
    }
    this.isLoaded = false;
    this.isLoading = false;
    this.lastError = null;

    // Clear stale legacy mock data from localStorage if present
    try {
      localStorage.removeItem('digitalvault_content_items_v2');
      localStorage.removeItem('digitalvault_categories_v2');
    } catch (e) {}

    // Initialize backend connection
    this.ready = this.init();
  }

  // Subscribe to changes
  subscribe(listener) {
    this.listeners.push(listener);
    return () => {
      this.listeners = this.listeners.filter(l => l !== listener);
    };
  }

  notify() {
    this.listeners.forEach(fn => {
      try {
        fn();
      } catch (err) {
        console.error('Error in dataStore subscriber:', err);
      }
    });
  }

  // Get CSRF cookie value for Django session requests
  getCsrfToken() {
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  // Generic authenticated fetch helper
  async apiFetch(url, options = {}) {
    const headers = options.headers ? { ...options.headers } : {};

    // Attach DRF Token if available
    if (this.token) {
      headers['Authorization'] = `Token ${this.token}`;
    }

    // Attach CSRF Token for mutating requests
    const method = (options.method || 'GET').toUpperCase();
    if (!['GET', 'HEAD', 'OPTIONS'].includes(method)) {
      const csrf = this.getCsrfToken();
      if (csrf) {
        headers['X-CSRFToken'] = csrf;
      }
    }

    // Do not set Content-Type if sending FormData (browser automatically sets boundary)
    if (!(options.body instanceof FormData) && !headers['Content-Type'] && method !== 'GET') {
      headers['Content-Type'] = 'application/json';
    }

    const response = await fetch(url, { credentials: 'same-origin', ...options, headers });

    if (response.status === 401 && this.token) {
      // Token might be stale or revoked
      this.token = '';
      localStorage.removeItem(AUTH_TOKEN_KEY);
    }

    return response;
  }

  // Check existing session / me endpoint
  async checkAuth() {
    try {
      // Ensure CSRF cookie is set
      await fetch('/api/auth/csrf/', { credentials: 'same-origin' }).catch(() => {});

      const res = await this.apiFetch('/api/auth/me/');
      if (res.ok) {
        const data = await res.json();
        this.currentUser = data.user || data;
        localStorage.setItem(USER_CACHE_KEY, JSON.stringify(this.currentUser));
        if (data.token) {
          this.token = data.token;
          localStorage.setItem(AUTH_TOKEN_KEY, this.token);
        }
        await this.loadFromBackend();
        return this.currentUser;
      }
    } catch (e) {
      console.warn('Check auth check error:', e);
    }

    this.currentUser = null;
    this.token = '';
    localStorage.removeItem(USER_CACHE_KEY);
    localStorage.removeItem(AUTH_TOKEN_KEY);
    this.items = [];
    this.categories = [];
    this.tasks = [];
    this.notify();
    return null;
  }

  // Authenticate user with username or email + password
  async login({ identifier, password }) {
    // Ensure CSRF token is available
    await fetch('/api/auth/csrf/', { credentials: 'same-origin' }).catch(() => {});

    const res = await this.apiFetch('/api/auth/login/', {
      method: 'POST',
      body: JSON.stringify({ identifier, password })
    });

    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      throw new Error(data.error || 'Invalid username or password.');
    }

    this.currentUser = data.user || data;
    localStorage.setItem(USER_CACHE_KEY, JSON.stringify(this.currentUser));
    if (data.token) {
      this.token = data.token;
      localStorage.setItem(AUTH_TOKEN_KEY, this.token);
    }

    await this.loadFromBackend();
    this.notify();
    return this.currentUser;
  }

  // Register new account
  async signup(payload) {
    // Ensure CSRF token is available
    await fetch('/api/auth/csrf/', { credentials: 'same-origin' }).catch(() => {});

    const res = await this.apiFetch('/api/auth/register/', {
      method: 'POST',
      body: JSON.stringify(payload)
    });

    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      let errMsg = 'Failed to create account.';
      if (data && typeof data === 'object') {
        const errors = [];
        for (const [k, v] of Object.entries(data)) {
          const val = Array.isArray(v) ? v.join(' ') : String(v);
          errors.push(val);
        }
        if (errors.length > 0) errMsg = errors.join(' ');
      }
      throw new Error(errMsg);
    }

    this.currentUser = data.user || data;
    localStorage.setItem(USER_CACHE_KEY, JSON.stringify(this.currentUser));
    if (data.token) {
      this.token = data.token;
      localStorage.setItem(AUTH_TOKEN_KEY, this.token);
    }

    await this.loadFromBackend();
    this.notify();
    return this.currentUser;
  }

  // Sign out user and invalidate session
  async logout() {
    try {
      await this.apiFetch('/api/auth/logout/', { method: 'POST' });
    } catch (e) {
      console.warn('Logout error:', e);
    }

    this.currentUser = null;
    this.token = '';
    localStorage.removeItem(AUTH_TOKEN_KEY);
    localStorage.removeItem(USER_CACHE_KEY);
    localStorage.removeItem('dv_user_profile');
    this.items = [];
    this.categories = [];
    this.tasks = [];
    this.notify();
  }

  // Load live data from SQLite via Django REST APIs
  async init() {
    this.isLoading = true;
    try {
      await this.checkAuth();
    } catch (err) {
      this.lastError = err;
      console.error('Failed to initialize session from backend:', err);
    } finally {
      this.isLoading = false;
      this.isLoaded = true;
      this.notify();
    }
  }

  async loadFromBackend() {
    if (!this.currentUser) {
      this.categories = [];
      this.items = [];
      this.tasks = [];
      this.notify();
      return;
    }

    try {
      const [catRes, contentRes, taskRes] = await Promise.all([
        this.apiFetch('/api/categories/'),
        this.apiFetch('/api/content/'),
        this.apiFetch('/api/tasks/')
      ]);

      if (catRes.ok) {
        const cats = await catRes.json();
        this.categories = Array.isArray(cats) ? cats : (cats.results || []);
      }

      if (contentRes.ok) {
        const items = await contentRes.json();
        this.items = Array.isArray(items) ? items : (items.results || []);
      }

      if (taskRes && taskRes.ok) {
        const tasks = await taskRes.json();
        this.tasks = Array.isArray(tasks) ? tasks : (tasks.results || []);
      }

      this.notify();
    } catch (err) {
      console.error('Error fetching data from backend:', err);
      throw err;
    }
  }

  // Get all content items
  getItems() {
    return [...this.items];
  }

  // Get single item by ID (numeric or string)
  getItem(itemId) {
    if (itemId === null || itemId === undefined) return null;
    return this.items.find(i => String(i.id) === String(itemId)) || null;
  }

  // Get categories with dynamic counts and recent previews calculated from live items
  getCategories() {
    return this.categories.map(cat => {
      const matchingItems = this.items.filter(item => {
        const catSlug = (cat.slug || '').toLowerCase();
        const catName = (cat.name || '').toLowerCase();
        const itemCat = (item.category || '').toLowerCase();
        const itemCatId = (item.categoryId || item.category_slug || '').toLowerCase();
        return itemCat === catName || itemCatId === catSlug || String(item.category_id) === String(cat.id);
      });

      const recentPreviews = matchingItems.slice(0, 3).map(i => ({
        id: i.id,
        title: i.title,
        type: i.type || i.content_type,
        dateDisplay: i.dateDisplay || 'Recently'
      }));

      return {
        ...cat,
        accentClass: cat.accentClass || cat.accent_class || 'cat-coding',
        count: matchingItems.length,
        recentPreviews
      };
    });
  }

  // Calculate live statistics
  getStats() {
    const total = this.items.length;
    const documents = this.items.filter(i => (i.type || i.content_type) === 'document').length;
    const images = this.items.filter(i => (i.type || i.content_type) === 'image').length;
    const videos = this.items.filter(i => (i.type || i.content_type) === 'video').length;
    const notes = this.items.filter(i => (i.type || i.content_type) === 'note').length;
    const links = this.items.filter(i => (i.type || i.content_type) === 'link').length;
    const favorites = this.items.filter(i => Boolean(i.isFavorite || i.is_favorite)).length;

    const taskStats = this.getTaskStats ? this.getTaskStats() : { total: 0, pending: 0, completed: 0, highPriority: 0, overdue: 0 };

    return {
      total,
      documents,
      images,
      videos,
      notes,
      links,
      favorites,
      categoriesCount: this.categories.length,
      tasksTotal: taskStats.total,
      tasksPending: taskStats.pending,
      tasksCompleted: taskStats.completed,
      tasksHighPriority: taskStats.highPriority,
      tasksOverdue: taskStats.overdue
    };
  }

  // Get favorite items directly
  getFavorites(sort = 'recent') {
    return this.filterItems({ onlyFavorites: true, sort });
  }

  // Filter & Sort content
  filterItems({ search = '', category = 'all', type = 'all', onlyFavorites = false, sort = 'recent' } = {}) {
    const normalizedSearch = search.trim().toLowerCase();

    const filtered = this.items.filter(item => {
      // Search matching (title, description, tags, category, platform, whySaved, noteBody)
      if (normalizedSearch) {
        const matchesTitle = item.title ? item.title.toLowerCase().includes(normalizedSearch) : false;
        const matchesDesc = item.description ? item.description.toLowerCase().includes(normalizedSearch) : false;
        const matchesTags = item.tags ? item.tags.some(t => String(t).toLowerCase().includes(normalizedSearch)) : false;
        const matchesCategory = item.category ? item.category.toLowerCase().includes(normalizedSearch) : false;
        const matchesPlatform = item.platform ? item.platform.toLowerCase().includes(normalizedSearch) : false;
        const matchesWhySaved = item.whySaved ? item.whySaved.toLowerCase().includes(normalizedSearch) : false;
        const matchesNote = item.noteBody ? item.noteBody.toLowerCase().includes(normalizedSearch) : false;

        if (!matchesTitle && !matchesDesc && !matchesTags && !matchesCategory && !matchesPlatform && !matchesWhySaved && !matchesNote) {
          return false;
        }
      }

      // Category matching
      if (category && category !== 'all') {
        const catLower = category.toLowerCase();
        const itemCatName = (item.category || '').toLowerCase();
        const itemCatId = (item.categoryId || item.category_slug || '').toLowerCase();
        if (itemCatId !== catLower && itemCatName !== catLower) {
          return false;
        }
      }

      // Type matching
      if (type !== 'all') {
        const itemType = (item.type || item.content_type || '').toLowerCase();
        if (itemType !== type.toLowerCase()) {
          return false;
        }
      }

      // Favorites filter
      if (onlyFavorites && !(item.isFavorite || item.is_favorite)) {
        return false;
      }

      return true;
    });

    // Sorting
    if (sort === 'oldest') {
      filtered.sort((a, b) => (a.timestamp || 0) - (b.timestamp || 0));
    } else if (sort === 'alpha-asc' || sort === 'a-z' || sort === 'title') {
      filtered.sort((a, b) => (a.title || '').localeCompare(b.title || ''));
    } else if (sort === 'alpha-desc' || sort === 'z-a') {
      filtered.sort((a, b) => (b.title || '').localeCompare(a.title || ''));
    } else {
      // Default: 'recent' (newest first)
      filtered.sort((a, b) => (b.timestamp || 0) - (a.timestamp || 0));
    }

    return filtered;
  }

  // Find 3-4 related items based on category and shared tags
  getRelatedItems(itemId, limit = 4) {
    const current = this.getItem(itemId);
    if (!current) return [];

    const others = this.items.filter(i => String(i.id) !== String(itemId));

    const scored = others.map(item => {
      let score = 0;
      if (item.category && current.category && item.category.toLowerCase() === current.category.toLowerCase()) {
        score += 3;
      }
      if (current.tags && item.tags) {
        const sharedTags = item.tags.filter(t => current.tags.includes(t));
        score += sharedTags.length * 2;
      }
      return { item, score };
    });

    scored.sort((a, b) => b.score - a.score || (b.item.timestamp || 0) - (a.item.timestamp || 0));
    return scored.slice(0, limit).map(s => s.item);
  }

  // Add new item: persists directly to SQLite via POST /api/content/
  async addItem(itemData) {
    const isFileUpload = (itemData.file instanceof File) || (itemData.fileData instanceof File);
    const fileObj = (itemData.file instanceof File) ? itemData.file : ((itemData.fileData instanceof File) ? itemData.fileData : null);
    let response;

    if (isFileUpload) {
      const formData = new FormData();
      formData.append('title', itemData.title);
      formData.append('content_type', itemData.type || itemData.content_type || 'document');
      formData.append('type', itemData.type || itemData.content_type || 'document');
      formData.append('category', itemData.category || 'Coding');
      formData.append('description', itemData.description || '');
      formData.append('url', itemData.url || '');
      formData.append('is_favorite', itemData.isFavorite ? 'true' : 'false');
      formData.append('why_saved', itemData.whySaved || '');
      formData.append('note_body', itemData.noteBody || '');
      formData.append('file', fileObj);

      if (itemData.tags && itemData.tags.length > 0) {
        formData.append('tags', itemData.tags.join(','));
      }

      response = await this.apiFetch('/api/content/', {
        method: 'POST',
        body: formData
      });
    } else {
      const payload = {
        title: itemData.title,
        content_type: itemData.type || 'document',
        type: itemData.type || 'document',
        category: itemData.category || 'Coding',
        tags: itemData.tags || [],
        description: itemData.description || '',
        url: itemData.url || '',
        is_favorite: Boolean(itemData.isFavorite),
        why_saved: itemData.whySaved || '',
        note_body: itemData.noteBody || ''
      };

      response = await this.apiFetch('/api/content/', {
        method: 'POST',
        body: JSON.stringify(payload)
      });
    }

    if (!response.ok) {
      const errData = await response.json().catch(() => ({}));
      let errMsg = '';
      if (errData && typeof errData === 'object') {
        errMsg = Object.entries(errData)
          .map(([k, v]) => `${Array.isArray(v) ? v.join(' ') : v}`)
          .join('\n');
      }
      throw new Error(errMsg || `Failed to save content (HTTP ${response.status})`);
    }

    const createdItem = await response.json();
    this.items.unshift(createdItem);
    this.notify();
    return createdItem;
  }

  // Update existing item: persists to SQLite via PATCH /api/content/{id}/
  async updateItem(itemId, updatedData) {
    const existingIndex = this.items.findIndex(i => String(i.id) === String(itemId));
    const isFileUpload = (updatedData.file instanceof File) || (updatedData.fileData instanceof File);
    const fileObj = (updatedData.file instanceof File) ? updatedData.file : ((updatedData.fileData instanceof File) ? updatedData.fileData : null);
    let response;

    if (isFileUpload) {
      const formData = new FormData();
      if (updatedData.title !== undefined) formData.append('title', updatedData.title);
      if (updatedData.type !== undefined) {
        formData.append('type', updatedData.type);
        formData.append('content_type', updatedData.type);
      }
      if (updatedData.category !== undefined) formData.append('category', updatedData.category);
      if (updatedData.tags !== undefined) {
        formData.append('tags', Array.isArray(updatedData.tags) ? updatedData.tags.join(',') : updatedData.tags);
      }
      if (updatedData.description !== undefined) formData.append('description', updatedData.description);
      if (updatedData.url !== undefined) formData.append('url', updatedData.url);
      if (updatedData.whySaved !== undefined) formData.append('why_saved', updatedData.whySaved);
      if (updatedData.revisitStatus !== undefined) formData.append('revisit_status', updatedData.revisitStatus);
      if (updatedData.noteBody !== undefined) formData.append('note_body', updatedData.noteBody);
      formData.append('file', fileObj);

      response = await this.apiFetch(`/api/content/${itemId}/`, {
        method: 'PATCH',
        body: formData
      });
    } else {
      const payload = {};
      if (updatedData.title !== undefined) payload.title = updatedData.title;
      if (updatedData.type !== undefined) {
        payload.type = updatedData.type;
        payload.content_type = updatedData.type;
      }
      if (updatedData.category !== undefined) payload.category = updatedData.category;
      if (updatedData.tags !== undefined) payload.tags = updatedData.tags;
      if (updatedData.description !== undefined) payload.description = updatedData.description;
      if (updatedData.url !== undefined) payload.url = updatedData.url;
      if (updatedData.whySaved !== undefined) payload.why_saved = updatedData.whySaved;
      if (updatedData.revisitStatus !== undefined) payload.revisit_status = updatedData.revisitStatus;
      if (updatedData.noteBody !== undefined) payload.note_body = updatedData.noteBody;

      response = await this.apiFetch(`/api/content/${itemId}/`, {
        method: 'PATCH',
        body: JSON.stringify(payload)
      });
    }

    if (!response.ok) {
      const errData = await response.json().catch(() => ({}));
      let errMsg = '';
      if (errData && typeof errData === 'object') {
        errMsg = Object.entries(errData)
          .map(([k, v]) => `${Array.isArray(v) ? v.join(' ') : v}`)
          .join('\n');
      }
      throw new Error(errMsg || `Update failed (HTTP ${response.status})`);
    }

    const updatedItem = await response.json();

    if (existingIndex !== -1) {
      this.items[existingIndex] = updatedItem;
    } else {
      this.items.push(updatedItem);
    }

    this.notify();
    return updatedItem;
  }

  // Update revisit status: PATCH /api/content/{id}/status/
  async updateRevisitStatus(itemId, status) {
    const item = this.getItem(itemId);
    if (!item) return null;

    item.revisitStatus = status;
    item.revisit_status = status;
    this.notify();

    try {
      const response = await this.apiFetch(`/api/content/${itemId}/status/`, {
        method: 'PATCH',
        body: JSON.stringify({ revisit_status: status })
      });
      if (response.ok) {
        const data = await response.json();
        Object.assign(item, data);
        this.notify();
      }
    } catch (e) {
      console.warn('Could not update status on server:', e);
    }

    return item;
  }

  // Toggle favorite status: POST /api/content/{id}/toggle-fav/
  async toggleFavorite(itemId) {
    const item = this.getItem(itemId);
    if (!item) return null;

    item.isFavorite = !item.isFavorite;
    item.is_favorite = item.isFavorite;
    this.notify();

    try {
      const response = await this.apiFetch(`/api/content/${itemId}/toggle-fav/`, {
        method: 'POST'
      });
      if (response.ok) {
        const data = await response.json();
        item.isFavorite = Boolean(data.is_favorite);
        item.is_favorite = item.isFavorite;
        this.notify();
      }
    } catch (e) {
      console.warn('Could not toggle favorite on server:', e);
    }

    return item;
  }

  // Delete item: DELETE /api/content/{id}/
  async deleteItem(itemId) {
    const index = this.items.findIndex(i => String(i.id) === String(itemId));
    if (index === -1) return null;

    const removed = this.items.splice(index, 1)[0];
    this.notify();

    try {
      const response = await this.apiFetch(`/api/content/${itemId}/`, {
        method: 'DELETE'
      });
      if (!response.ok && response.status !== 204) {
        console.warn(`Server responded with ${response.status} upon item deletion.`);
      }
    } catch (e) {
      console.warn('Failed to delete item from server:', e);
    }

    return removed;
  }

  // Add new Category: POST /api/categories/
  async addCategory({ name, icon, description, accentClass }) {
    const trimmedName = name ? name.trim() : '';
    if (!trimmedName) {
      throw new Error('Category name is required.');
    }

    const exists = this.categories.some(c => c.name.toLowerCase() === trimmedName.toLowerCase());
    if (exists) {
      throw new Error(`A category named "${trimmedName}" already exists.`);
    }

    const accentPalettes = ['cat-coding', 'cat-study', 'cat-career', 'cat-projects', 'cat-design', 'cat-personal'];
    const chosenAccent = accentClass || accentPalettes[this.categories.length % accentPalettes.length];

    const response = await this.apiFetch('/api/categories/', {
      method: 'POST',
      body: JSON.stringify({
        name: trimmedName,
        icon: icon || 'folder-git',
        accent_class: chosenAccent,
        description: description ? description.trim() : `Saved resources for ${trimmedName}`
      })
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      throw new Error(err.name ? err.name[0] : (err.detail || 'Failed to create category'));
    }

    const newCategory = await response.json();
    this.categories.push(newCategory);
    this.notify();
    return newCategory;
  }

  // Delete Category: DELETE /api/categories/{id}/
  async deleteCategory(categoryId) {
    const index = this.categories.findIndex(c => String(c.id) === String(categoryId));
    if (index === -1) return null;

    const removed = this.categories.splice(index, 1)[0];
    this.notify();

    try {
      await this.apiFetch(`/api/categories/${categoryId}/`, { method: 'DELETE' });
    } catch (e) {
      console.warn('Failed to delete category on server:', e);
    }
    return removed;
  }

  // ==========================================================================
  // Task Management (To-Do List / Task Manager)
  // ==========================================================================
  getTasks() {
    return [...this.tasks];
  }

  getTask(taskId) {
    if (taskId === null || taskId === undefined) return null;
    return this.tasks.find(t => String(t.id) === String(taskId)) || null;
  }

  getTaskStats() {
    const total = this.tasks.length;
    const completed = this.tasks.filter(t => Boolean(t.is_completed || t.isCompleted)).length;
    const pending = total - completed;
    const highPriority = this.tasks.filter(t => !Boolean(t.is_completed || t.isCompleted) && (t.priority || '').toLowerCase() === 'high').length;

    // Overdue count: incomplete tasks with due date in the past
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    const overdue = this.tasks.filter(t => {
      if (Boolean(t.is_completed || t.isCompleted)) return false;
      const dStr = t.due_date || t.dueDate;
      if (!dStr) return false;
      const d = new Date(dStr + 'T00:00:00');
      return !isNaN(d) && d < today;
    }).length;

    return {
      total,
      pending,
      completed,
      highPriority,
      overdue
    };
  }

  getUpcomingTasks(limit = 4) {
    const incomplete = this.tasks.filter(t => !Boolean(t.is_completed || t.isCompleted));
    const today = new Date();
    today.setHours(0, 0, 0, 0);

    return incomplete.sort((a, b) => {
      const dateA = (a.due_date || a.dueDate) ? new Date((a.due_date || a.dueDate) + 'T00:00:00') : null;
      const dateB = (b.due_date || b.dueDate) ? new Date((b.due_date || b.dueDate) + 'T00:00:00') : null;

      // Both have due dates
      if (dateA && dateB) return dateA - dateB;
      // Only A has due date: A comes first
      if (dateA && !dateB) return -1;
      // Only B has due date: B comes first
      if (!dateA && dateB) return 1;

      // Neither has due date: sort by priority (high > medium > low), then created_at
      const prioOrder = { high: 1, medium: 2, low: 3 };
      const prioA = prioOrder[(a.priority || '').toLowerCase()] || 4;
      const prioB = prioOrder[(b.priority || '').toLowerCase()] || 4;
      if (prioA !== prioB) return prioA - prioB;

      const timeA = new Date(a.created_at || 0).getTime();
      const timeB = new Date(b.created_at || 0).getTime();
      return timeB - timeA;
    }).slice(0, limit);
  }

  filterTasks({ search = '', status = 'all', priority = 'all', sort = 'recent' } = {}) {
    const q = search.trim().toLowerCase();

    let filtered = this.tasks.filter(task => {
      const isComp = Boolean(task.is_completed || task.isCompleted);
      const prio = (task.priority || 'medium').toLowerCase();

      // Search match (title, description)
      if (q) {
        const titleMatch = (task.title || '').toLowerCase().includes(q);
        const descMatch = (task.description || '').toLowerCase().includes(q);
        if (!titleMatch && !descMatch) return false;
      }

      // Status filter
      if (status === 'pending' && isComp) return false;
      if (status === 'completed' && !isComp) return false;
      if (status === 'high' && (isComp || prio !== 'high')) return false;

      // Priority filter
      if (priority !== 'all' && prio !== priority.toLowerCase()) return false;

      return true;
    });

    // Sorting
    filtered.sort((a, b) => {
      const isCompA = Boolean(a.is_completed || a.isCompleted);
      const isCompB = Boolean(b.is_completed || b.isCompleted);

      // Keep active tasks above completed tasks by default unless explicitly sorted
      if (status === 'all' && isCompA !== isCompB) {
        return isCompA ? 1 : -1;
      }

      if (sort === 'due-date' || sort === 'due_date') {
        const dateA = (a.due_date || a.dueDate) ? new Date((a.due_date || a.dueDate) + 'T00:00:00') : null;
        const dateB = (b.due_date || b.dueDate) ? new Date((b.due_date || b.dueDate) + 'T00:00:00') : null;
        if (dateA && dateB) return dateA - dateB;
        if (dateA && !dateB) return -1;
        if (!dateA && dateB) return 1;
        return new Date(b.created_at || 0) - new Date(a.created_at || 0);
      } else if (sort === 'priority') {
        const prioOrder = { high: 1, medium: 2, low: 3 };
        const pA = prioOrder[(a.priority || '').toLowerCase()] || 4;
        const pB = prioOrder[(b.priority || '').toLowerCase()] || 4;
        if (pA !== pB) return pA - pB;
        return new Date(b.created_at || 0) - new Date(a.created_at || 0);
      } else if (sort === 'oldest') {
        return new Date(a.created_at || 0) - new Date(b.created_at || 0);
      } else if (sort === 'title') {
        return (a.title || '').localeCompare(b.title || '');
      } else {
        // Default: 'recent'
        return new Date(b.created_at || 0) - new Date(a.created_at || 0);
      }
    });

    return filtered;
  }

  async addTask({ title, description = '', dueDate = null, priority = 'medium', isCompleted = false }) {
    const trimmedTitle = title ? title.trim() : '';
    if (!trimmedTitle) {
      throw new Error('Task title is required.');
    }

    const payload = {
      title: trimmedTitle,
      description: description ? description.trim() : '',
      due_date: dueDate || null,
      priority: (priority || 'medium').toLowerCase(),
      is_completed: Boolean(isCompleted)
    };

    const response = await this.apiFetch('/api/tasks/', {
      method: 'POST',
      body: JSON.stringify(payload)
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      let msg = 'Failed to create task';
      if (err && typeof err === 'object') {
        msg = Object.values(err).flat().join(' ');
      }
      throw new Error(msg);
    }

    const newTask = await response.json();
    this.tasks.unshift(newTask);
    this.notify();
    return newTask;
  }

  async updateTask(taskId, updates) {
    const existingIndex = this.tasks.findIndex(t => String(t.id) === String(taskId));
    if (existingIndex === -1) {
      throw new Error('Task not found.');
    }

    const payload = {};
    if (updates.title !== undefined) payload.title = updates.title.trim();
    if (updates.description !== undefined) payload.description = updates.description.trim();
    if (updates.dueDate !== undefined) payload.due_date = updates.dueDate || null;
    if (updates.due_date !== undefined) payload.due_date = updates.due_date || null;
    if (updates.priority !== undefined) payload.priority = updates.priority.toLowerCase();
    if (updates.isCompleted !== undefined) payload.is_completed = Boolean(updates.isCompleted);
    if (updates.is_completed !== undefined) payload.is_completed = Boolean(updates.is_completed);

    const response = await this.apiFetch(`/api/tasks/${taskId}/`, {
      method: 'PATCH',
      body: JSON.stringify(payload)
    });

    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      let msg = 'Failed to update task';
      if (err && typeof err === 'object') {
        msg = Object.values(err).flat().join(' ');
      }
      throw new Error(msg);
    }

    const updatedTask = await response.json();
    this.tasks[existingIndex] = updatedTask;
    this.notify();
    return updatedTask;
  }

  async toggleTaskComplete(taskId) {
    const task = this.getTask(taskId);
    if (!task) return null;

    // Optimistic toggle in local memory
    const prevStatus = Boolean(task.is_completed || task.isCompleted);
    const newStatus = !prevStatus;
    task.is_completed = newStatus;
    task.isCompleted = newStatus;
    this.notify();

    try {
      const response = await this.apiFetch(`/api/tasks/${taskId}/toggle-complete/`, {
        method: 'POST'
      });

      if (response.ok) {
        const data = await response.json();
        Object.assign(task, data);
        this.notify();
      } else {
        // Revert on error
        task.is_completed = prevStatus;
        task.isCompleted = prevStatus;
        this.notify();
        throw new Error(`Failed to update task completion (HTTP ${response.status})`);
      }
    } catch (e) {
      task.is_completed = prevStatus;
      task.isCompleted = prevStatus;
      this.notify();
      throw e;
    }

    return task;
  }

  async deleteTask(taskId) {
    const index = this.tasks.findIndex(t => String(t.id) === String(taskId));
    if (index === -1) return null;

    const removed = this.tasks.splice(index, 1)[0];
    this.notify();

    try {
      const response = await this.apiFetch(`/api/tasks/${taskId}/`, {
        method: 'DELETE'
      });
      if (!response.ok && response.status !== 204) {
        console.warn(`Server responded with ${response.status} upon task deletion.`);
      }
    } catch (e) {
      console.warn('Failed to delete task from server:', e);
    }

    return removed;
  }

  // Clear all content: POST /api/content/clear-all/
  async clearAll() {
    this.items = [];
    this.notify();

    try {
      await this.apiFetch('/api/content/clear-all/', { method: 'POST' });
    } catch (e) {
      console.warn('Failed to clear all items on server:', e);
    }
  }

  // Export full workspace snapshot from server
  async exportData() {
    const response = await this.apiFetch('/api/content/export/');
    if (response.ok) {
      return response.json();
    }
    throw new Error('Failed to export data from server');
  }
}

// Export singleton instance
window.dataStore = new ContentDataStore();
