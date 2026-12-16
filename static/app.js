/* 塑胶原料进货价 — 原生 JavaScript（ES2020），无框架、无打包。 */
(function () {
  'use strict';

  var body = document.body;
  var UNIT = body.dataset.unit || '元/公斤';
  var PER_PAGE = Number(body.dataset.perPage || 50);

  function $(id) {
    return document.getElementById(id);
  }

  var el = {
    q: $('q'),
    sort: $('sort'),
    sortDrawer: $('sort-drawer'),
    sortCurrent: $('sort-current'),
    clear: $('clear-btn'),
    add: $('add-btn'),
    status: $('status'),
    rows: $('rows'),
    empty: $('empty'),
    emptyText: $('empty-text'),
    emptyAction: $('empty-action'),
    pager: $('pager'),
    prev: $('prev'),
    next: $('next'),
    pageInfo: $('page-info'),
    editDialog: $('edit-dialog'),
    editForm: $('edit-form'),
    editTitle: $('edit-title'),
    editName: $('edit-name'),
    editPrice: $('edit-price'),
    editCancel: $('edit-cancel'),
    editSave: $('edit-save'),
    nameError: $('name-error'),
    priceError: $('price-error'),
    merchantSelect: $('edit-merchant'),
    merchantError: $('merchant-field-error'),
    formError: $('form-error'),
    editMeta: $('edit-meta'),
    metaCreated: $('meta-created'),
    metaUpdated: $('meta-updated'),
    confirmDialog: $('confirm-dialog'),
    confirmText: $('confirm-text'),
    confirmCancel: $('confirm-cancel'),
    confirmDelete: $('confirm-delete')
  };

  var state = {
    q: '',
    sort: 'updated',
    page: 1,
    perPage: PER_PAGE,
    pages: 0,
    total: 0,
    items: [],
    editing: null,
    deleting: null,
    merchants: []
  };

  var priceFormat = new Intl.NumberFormat('zh-CN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  });

  // 绝对时间，精确到秒：2026-12-04 14:55:47（按设备本地时区）
  function pad2(value) {
    return value < 10 ? '0' + value : String(value);
  }

  function formatDateTime(iso) {
    if (!iso) {
      return '';
    }
    var date = new Date(iso);
    if (isNaN(date.getTime())) {
      return String(iso);
    }
    return (
      date.getFullYear() +
      '-' + pad2(date.getMonth() + 1) +
      '-' + pad2(date.getDate()) +
      ' ' + pad2(date.getHours()) +
      ':' + pad2(date.getMinutes()) +
      ':' + pad2(date.getSeconds())
    );
  }

  var controller = null;
  var timer = null;

  // 页面结构与脚本版本不匹配时（例如浏览器拿到缓存的旧脚本）直接提示，而不是白屏
  ['q', 'sort', 'rows', 'status'].forEach(function (key) {
    if (!el[key]) {
      var statusEl = document.getElementById('status');
      if (statusEl) {
        statusEl.textContent = '页面已更新，请刷新后重试';
      }
      throw new Error('missing element: ' + key);
    }
  });

  window.addEventListener('error', function () {
    if (el.status && !el.status.textContent) {
      el.status.textContent = '页面脚本出错，请刷新重试';
    }
  });

  /* ---------- 基础工具 ---------- */

  function setStatus(text, kind) {
    el.status.textContent = text || '';
    el.status.className = 'status' + (kind === 'error' ? ' error' : '');
  }

  /* ---------- 顶部提示条 ---------- */

  var toastTimer = null;
  var toastHideTimer = null;

  function showToast(message) {
    var toast = document.getElementById('toast');
    if (!toast) {
      return;
    }
    toast.textContent = message || '操作未完成';
    if (typeof toast.showPopover === 'function') {
      try {
        toast.showPopover();
      } catch (error) {
        /* 已经打开或浏览器不支持，忽略 */
      }
    }
    window.requestAnimationFrame(function () {
      toast.classList.add('is-visible');
    });
    window.clearTimeout(toastTimer);
    window.clearTimeout(toastHideTimer);
    toastTimer = window.setTimeout(function () {
      toast.classList.remove('is-visible');
      toastHideTimer = window.setTimeout(function () {
        if (typeof toast.hidePopover === 'function') {
          try {
            toast.hidePopover();
          } catch (error) {
            /* 已经关闭 */
          }
        }
      }, 220);
    }, 3200);
  }

  function showEmpty(text, actionLabel, action) {
    el.empty.hidden = false;
    el.emptyText.textContent = text;
    if (actionLabel) {
      el.emptyAction.hidden = false;
      el.emptyAction.textContent = actionLabel;
      el.emptyAction.onclick = action || null;
    } else {
      el.emptyAction.hidden = true;
      el.emptyAction.onclick = null;
    }
  }

  function hideEmpty() {
    el.empty.hidden = true;
    el.emptyAction.hidden = true;
    el.emptyAction.onclick = null;
  }

  function api(path, options) {
    var opts = options || {};
    var headers = Object.assign({ Accept: 'application/json' }, opts.headers || {});
    if (opts.body !== undefined) {
      headers['Content-Type'] = 'application/json';
    }
    var init = Object.assign({ credentials: 'same-origin' }, opts, { headers: headers });
    return fetch(path, init).then(function (response) {
      var parse = response.status === 204 ? Promise.resolve(null) : response.json().catch(function () {
        return null;
      });
      return parse.then(function (payload) {
        if (response.ok) {
          return payload;
        }
        var error = new Error((payload && (payload.message || payload.error)) || '请求失败');
        error.status = response.status;
        error.payload = payload;
        throw error;
      });
    });
  }

  function buildQuery() {
    var params = new URLSearchParams();
    if (state.q) params.set('q', state.q);
    params.set('sort', state.sort);
    params.set('page', String(state.page));
    params.set('per_page', String(state.perPage));
    return params.toString();
  }

  function hasFilter() {
    return Boolean(state.q);
  }

  /* ---------- 列表加载与渲染 ---------- */

  function load() {
    if (controller) {
      controller.abort();
    }
    controller = window.AbortController ? new AbortController() : null;
    setStatus('加载中…');
    hideEmpty();

    var options = controller ? { signal: controller.signal } : {};
    return api('/api/products?' + buildQuery(), options)
      .then(function (data) {
        state.items = data.items || [];
        state.total = data.total || 0;
        state.pages = data.pages || 0;
        state.page = data.page || 1;
        render();
        setStatus(hasFilter() ? '命中 ' + state.total + ' 项' : '共 ' + state.total + ' 项');
      })
      .catch(function (error) {
        if (error.name === 'AbortError') {
          return;
        }
        state.items = [];
        state.total = 0;
        state.pages = 0;
        render();
        showEmpty('读取失败：' + error.message, '重试', load);
        setStatus('加载失败', 'error');
      });
  }

  function render() {
    el.rows.textContent = '';

    if (!state.items.length) {
      el.pager.hidden = true;
      if (hasFilter()) {
        showEmpty('没有匹配的货品，换个关键词试试。', '清除条件', clearFilters);
      } else {
        showEmpty('目录还是空的，先新增一项货品。', '新增货品', function () {
          openEditor(null);
        });
      }
      return;
    }

    var fragment = document.createDocumentFragment();
    state.items.forEach(function (item) {
      fragment.appendChild(renderRow(item));
    });
    el.rows.appendChild(fragment);

    el.pager.hidden = state.pages <= 1;
    el.prev.disabled = state.page <= 1;
    el.next.disabled = state.page >= state.pages;
    el.pageInfo.textContent = '第 ' + state.page + ' / ' + state.pages + ' 页 · 共 ' + state.total + ' 项';
  }

  function renderRow(item) {
    var tr = document.createElement('tr');

    var nameCell = document.createElement('td');
    nameCell.className = 'name-cell';
    var nameText = document.createElement('span');
    nameText.className = 'name-text';
    nameText.textContent = item.name;
    nameText.title = item.name;
    nameCell.appendChild(nameText);
    if (item.merchant_name) {
      var merchantTag = document.createElement('span');
      merchantTag.className = 'merchant-tag';
      merchantTag.textContent = item.merchant_name;
      nameCell.appendChild(merchantTag);
    }

    var priceCell = document.createElement('td');
    priceCell.className = 'num';
    var price = document.createElement('span');
    price.className = 'price-cell';
    price.textContent = priceFormat.format(Number(item.price));
    var unit = document.createElement('small');
    unit.textContent = UNIT;
    price.appendChild(unit);
    priceCell.appendChild(price);

    var timeCell = document.createElement('td');
    timeCell.className = 'time-cell';
    var created = document.createElement('time');
    // 改过的货品只显示修改时间；没改过的就是添加时间
    var edited = Boolean(item.updated_at && item.updated_at !== item.created_at);
    var shown = formatDateTime(edited ? item.updated_at : item.created_at);
    created.dateTime = (edited ? item.updated_at : item.created_at) || '';
    created.textContent = shown;
    created.title = edited
      ? '添加于 ' + formatDateTime(item.created_at) + ' · 最近更新 ' + shown
      : '添加于 ' + shown;
    timeCell.appendChild(created);

    var actions = document.createElement('td');
    actions.className = 'actions';
    var wrap = document.createElement('div');
    wrap.className = 'row-actions';

    var edit = document.createElement('button');
    edit.type = 'button';
    edit.className = 'btn ghost';
    edit.textContent = '编辑';
    edit.dataset.action = 'edit';
    edit.dataset.id = String(item.id);
    edit.setAttribute('aria-label', '编辑 ' + item.name);

    var remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'btn ghost';
    remove.textContent = '删除';
    remove.dataset.action = 'delete';
    remove.dataset.id = String(item.id);
    remove.setAttribute('aria-label', '删除 ' + item.name);

    wrap.appendChild(edit);
    wrap.appendChild(remove);
    actions.appendChild(wrap);

    tr.appendChild(nameCell);
    tr.appendChild(priceCell);
    tr.appendChild(timeCell);
    tr.appendChild(actions);
    return tr;
  }

  /* ---------- 筛选交互 ---------- */

  function scheduleLoad() {
    if (timer) {
      window.clearTimeout(timer);
    }
    timer = window.setTimeout(function () {
      timer = null;
      load();
    }, 260);
  }

  function syncFilters() {
    state.q = el.q.value.trim();
    state.page = 1;
  }

  function clearFilters() {
    el.q.value = '';
    el.sort.value = 'updated';
    syncFilters();
    state.sort = 'updated';
    syncSortLabel();
    load();
    // 不自动聚焦关键词输入框，避免手机上弹出键盘
  }

  function syncSortLabel() {
    var option = el.sort.options[el.sort.selectedIndex];
    if (el.sortCurrent && option) {
      el.sortCurrent.textContent = option.textContent;
    }
  }

  el.q.addEventListener('input', function () {
    syncFilters();
    scheduleLoad();
  });

  /* 收起手机软键盘：主动失焦；iOS 个别版本需要 readOnly 兜底 */
  function hideKeyboard(input) {
    if (!input) {
      return;
    }
    input.blur();
    if (document.activeElement === input) {
      var wasReadOnly = input.readOnly;
      input.readOnly = true;
      input.blur();
      window.setTimeout(function () {
        input.readOnly = wasReadOnly;
      }, 60);
    }
  }

  // 手机键盘上的「确认 / 搜索」键：立即执行检索并收起键盘
  el.q.addEventListener('keydown', function (event) {
    if (event.key !== 'Enter') {
      return;
    }
    event.preventDefault();
    syncFilters();
    if (timer) {
      window.clearTimeout(timer);
      timer = null;
    }
    load();
    hideKeyboard(el.q);
  });

  el.q.addEventListener('search', function () {
    // 部分浏览器在按「搜索」键时只发 search 事件
    hideKeyboard(el.q);
  });

  el.sort.addEventListener('change', function () {
    state.sort = el.sort.value;
    state.page = 1;
    syncSortLabel();
    if (el.sortDrawer) {
      el.sortDrawer.open = false;
    }
    load();
  });

  el.clear.addEventListener('click', clearFilters);

  el.prev.addEventListener('click', function () {
    if (state.page > 1) {
      state.page -= 1;
      load();
    }
  });

  el.next.addEventListener('click', function () {
    if (state.page < state.pages) {
      state.page += 1;
      load();
    }
  });

  document.addEventListener('keydown', function (event) {
    if (event.key !== '/' || event.metaKey || event.ctrlKey || event.altKey) {
      return;
    }
    var target = event.target;
    var tag = target && target.tagName ? target.tagName.toLowerCase() : '';
    if (tag === 'input' || tag === 'textarea' || tag === 'select' || (target && target.isContentEditable)) {
      return;
    }
    if (document.querySelector('dialog[open]')) {
      return;
    }
    event.preventDefault();
    el.q.focus();
    el.q.select();
  });

  /* ---------- 编辑 / 新增 ---------- */

  function clearFormErrors() {
    el.nameError.hidden = true;
    el.nameError.textContent = '';
    el.priceError.hidden = true;
    el.priceError.textContent = '';
    el.merchantError.hidden = true;
    el.merchantError.textContent = '';
    el.formError.hidden = true;
    el.formError.textContent = '';
  }

  function showFieldError(field, message) {
    if (!message) {
      return;
    }
    if (field === 'name') {
      el.nameError.textContent = message;
      el.nameError.hidden = false;
    } else if (field === 'price') {
      el.priceError.textContent = message;
      el.priceError.hidden = false;
    } else if (field === 'merchant_id') {
      el.merchantError.textContent = message;
      el.merchantError.hidden = false;
    } else {
      el.formError.textContent = message;
      el.formError.hidden = false;
    }
  }

  function loadMerchants() {
    return api('/api/merchants')
      .then(function (data) {
        state.merchants = data.items || [];
        var current = el.merchantSelect.value;
        el.merchantSelect.textContent = '';
        var blank = document.createElement('option');
        blank.value = '';
        blank.textContent = '未指定商家';
        el.merchantSelect.appendChild(blank);
        state.merchants.forEach(function (merchant) {
          var option = document.createElement('option');
          option.value = String(merchant.id);
          option.textContent = merchant.name;
          el.merchantSelect.appendChild(option);
        });
        if (current) {
          el.merchantSelect.value = current;
        }
      })
      .catch(function () {
        /* 商家加载失败不阻塞货品编辑，下拉只剩「未指定商家」 */
      });
  }

  function openEditor(item) {
    state.editing = item;
    clearFormErrors();
    el.editTitle.textContent = item ? '编辑货品' : '新增货品';
    el.editName.value = item ? item.name : '';
    el.editPrice.value = item ? String(item.price) : '';
    el.merchantSelect.value = item && item.merchant_id ? String(item.merchant_id) : '';
    // 已有货品才展示时间；新增时隐藏，避免出现一行空白
    if (item) {
      el.metaCreated.textContent = formatDateTime(item.created_at);
      el.metaCreated.setAttribute('datetime', item.created_at || '');
      el.metaUpdated.textContent = formatDateTime(item.updated_at);
      el.metaUpdated.setAttribute('datetime', item.updated_at || '');
      el.editMeta.hidden = false;
    } else {
      el.metaCreated.textContent = '';
      el.metaUpdated.textContent = '';
      el.editMeta.hidden = true;
    }
    el.editSave.disabled = false;
    if (typeof el.editDialog.showModal === 'function') {
      el.editDialog.showModal();
    } else {
      el.editDialog.setAttribute('open', 'open');
    }
    // 只打开窗口：不聚焦、不全选品名（手机上也不会弹键盘）
    el.editDialog.setAttribute('tabindex', '-1');
    el.editDialog.focus({ preventScroll: true });
  }

  function closeEditor() {
    state.editing = null;
    if (el.editDialog.open) {
      el.editDialog.close();
    } else {
      el.editDialog.removeAttribute('open');
    }
  }

  el.add.addEventListener('click', function () {
    openEditor(null);
  });

  el.editCancel.addEventListener('click', closeEditor);

  el.rows.addEventListener('click', function (event) {
    var button = event.target.closest('button[data-action]');
    if (!button) {
      return;
    }
    var id = Number(button.dataset.id);
    var item = state.items.filter(function (entry) {
      return entry.id === id;
    })[0];
    if (!item) {
      return;
    }
    if (button.dataset.action === 'edit') {
      openEditor(item);
    } else if (button.dataset.action === 'delete') {
      openConfirm(item);
    }
  });

  el.editForm.addEventListener('submit', function (event) {
    event.preventDefault();
    clearFormErrors();

    var editing = state.editing;
    var name = el.editName.value.trim();
    var price = el.editPrice.value.trim();
    var merchantValue = el.merchantSelect.value;
    var merchantId = merchantValue ? Number(merchantValue) : null;
    var payload = {};

    // 新增必须指定商家；后端同样校验
    if (!editing && !merchantValue) {
      showFieldError('merchant_id', '请选择商家');
      el.merchantSelect.focus();
      return;
    }

    if (editing) {
      payload.version = editing.version;
      if (name !== editing.name) {
        payload.name = name;
      }
      if (price !== String(editing.price)) {
        payload.price = price;
      }
      if ((editing.merchant_id || null) !== merchantId) {
        payload.merchant_id = merchantId;
      }
      if (!('name' in payload) && !('price' in payload) && !('merchant_id' in payload)) {
        closeEditor();
        return;
      }
    } else {
      payload.name = name;
      payload.price = price;
      payload.merchant_id = merchantId;
    }

    el.editSave.disabled = true;
    var request = editing
      ? api('/api/products/' + editing.id, { method: 'PUT', body: JSON.stringify(payload) })
      : api('/api/products', { method: 'POST', body: JSON.stringify(payload) });

    request
      .then(function (result) {
        closeEditor();
        return load().then(function () {
          setStatus((editing ? '已保存：' : '已新增：') + result.name);
        });
      })
      .catch(function (error) {
        var fields = (error.payload && error.payload.fields) || {};
        if (error.status === 400) {
          showFieldError('name', fields.name);
          showFieldError('price', fields.price);
          showFieldError('merchant_id', fields.merchant_id);
          if (!fields.name && !fields.price && !fields.merchant_id) {
            showFieldError('form', error.message);
          }
          return;
        }
        if (error.payload && error.payload.error === 'duplicate_name') {
          // 同一商家下重名：顶部红色提示，只说结论，不关闭弹窗
          showToast('货品名已存在');
          el.editName.focus();
          return;
        }
        showFieldError('form', error.message);
      })
      .then(function () {
        el.editSave.disabled = false;
      });
  });

  /* ---------- 删除确认 ---------- */

  function openConfirm(item) {
    state.deleting = item;
    el.confirmText.textContent = '';
    var prefix = document.createTextNode('确认删除「');
    var strong = document.createElement('strong');
    strong.textContent = item.name;
    var suffix = document.createTextNode('」？删除后不能恢复。');
    el.confirmText.appendChild(prefix);
    el.confirmText.appendChild(strong);
    el.confirmText.appendChild(suffix);
    el.confirmDelete.disabled = false;
    if (typeof el.confirmDialog.showModal === 'function') {
      el.confirmDialog.showModal();
    } else {
      el.confirmDialog.setAttribute('open', 'open');
    }
    el.confirmCancel.focus();
  }

  function closeConfirm() {
    state.deleting = null;
    if (el.confirmDialog.open) {
      el.confirmDialog.close();
    } else {
      el.confirmDialog.removeAttribute('open');
    }
  }

  el.confirmCancel.addEventListener('click', closeConfirm);

  el.confirmDelete.addEventListener('click', function () {
    var item = state.deleting;
    if (!item) {
      return;
    }
    el.confirmDelete.disabled = true;
    api('/api/products/' + item.id + '?version=' + encodeURIComponent(item.version), { method: 'DELETE' })
      .then(function () {
        closeConfirm();
        return load().then(function () {
          setStatus('已删除：' + item.name);
        });
      })
      .catch(function (error) {
        closeConfirm();
        setStatus('删除失败：' + error.message, 'error');
        if (error.status === 409) {
          load();
        }
      })
      .then(function () {
        el.confirmDelete.disabled = false;
      });
  });

  /* ---------- 启动 ---------- */

  syncSortLabel();
  loadMerchants();
  load();

  // 商家卡片改名/新增后，编辑弹窗的下拉要跟着更新
  document.addEventListener('merchants:changed', function () {
    loadMerchants().then(function () {
      load();
    });
  });
})();
