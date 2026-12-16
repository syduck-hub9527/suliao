/* 商家卡片：列表、新增、改名、删除。原生 JavaScript，无框架。 */
(function () {
  'use strict';

  var $ = function (id) { return document.getElementById(id); };

  var el = {
    grid: $('merchant-grid'),
    toggle: $('merchants-toggle'),
    status: $('merchant-status'),
    add: $('merchant-add'),
    dialog: $('merchant-dialog'),
    form: $('merchant-form'),
    title: $('merchant-title'),
    name: $('merchant-name'),
    error: $('merchant-error'),
    cancel: $('merchant-cancel'),
    save: $('merchant-save'),
    confirm: $('merchant-confirm'),
    confirmText: $('merchant-confirm-text'),
    confirmCancel: $('merchant-confirm-cancel'),
    confirmDelete: $('merchant-confirm-delete')
  };

  if (!el.grid) {
    return;
  }

  var state = { items: [], editing: null, deleting: null };
  var loadedOnce = false;
  var COLLAPSE_KEY = 'suliao.merchants.collapsed';

  /* ---------- 折叠 / 展开 ---------- */

  function setCollapsed(collapsed, persist) {
    if (!el.toggle || !el.grid) {
      return;
    }
    el.toggle.setAttribute('aria-expanded', String(!collapsed));
    el.grid.hidden = collapsed;
    if (persist) {
      try {
        localStorage.setItem(COLLAPSE_KEY, collapsed ? '1' : '0');
      } catch (error) {
        /* 隐私模式下 localStorage 不可用，忽略即可 */
      }
    }
  }

  function readCollapsed() {
    try {
      return localStorage.getItem(COLLAPSE_KEY) === '1';
    } catch (error) {
      return false;
    }
  }

  if (el.toggle) {
    el.toggle.addEventListener('click', function () {
      var expanded = el.toggle.getAttribute('aria-expanded') === 'true';
      setCollapsed(expanded, true);
    });
    setCollapsed(readCollapsed(), false);
  }

  function setStatus(text, isError) {
    el.status.textContent = text || '';
    el.status.className = 'status' + (isError ? ' error' : '');
  }

  function api(path, options) {
    var opts = options || {};
    var headers = { Accept: 'application/json' };
    if (opts.body !== undefined) {
      headers['Content-Type'] = 'application/json';
    }
    return fetch(path, Object.assign({ credentials: 'same-origin' }, opts, { headers: headers }))
      .then(function (response) {
        return response.json().catch(function () { return null; }).then(function (payload) {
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

  function render() {
    el.grid.textContent = '';

    if (!state.items.length) {
      var empty = document.createElement('li');
      empty.className = 'merchant-empty';
      empty.textContent = '还没有商家卡片，点上方「新增商家」添加。';
      el.grid.appendChild(empty);
      setStatus('0 个商家');
      return;
    }

    state.items.forEach(function (merchant) {
      el.grid.appendChild(renderCard(merchant));
    });
    setStatus('共 ' + state.items.length + ' 个商家');
  }

  function renderCard(merchant) {
    var li = document.createElement('li');
    li.className = 'merchant-card';

    var open = document.createElement('button');
    open.type = 'button';
    open.className = 'merchant-open';
    open.dataset.action = 'rename';
    open.dataset.id = String(merchant.id);
    open.setAttribute('aria-label', '修改 ' + merchant.name + ' 的名称');

    var name = document.createElement('span');
    name.className = 'merchant-name';
    name.textContent = merchant.name;

    var hint = document.createElement('span');
    hint.className = 'merchant-hint';
    hint.textContent = '点击改名';

    open.appendChild(name);
    open.appendChild(hint);

    var remove = document.createElement('button');
    remove.type = 'button';
    remove.className = 'merchant-remove';
    remove.dataset.action = 'delete';
    remove.dataset.id = String(merchant.id);
    remove.setAttribute('aria-label', '删除商家 ' + merchant.name);
    remove.textContent = '删除';

    li.appendChild(open);
    li.appendChild(remove);
    return li;
  }

  function load() {
    return api('/api/merchants')
      .then(function (data) {
        state.items = data.items || [];
        render();
        // 首次加载不广播，避免货品页在启动时重复请求
        if (loadedOnce) {
          document.dispatchEvent(new CustomEvent('merchants:changed'));
        }
        loadedOnce = true;
      })
      .catch(function (error) {
        setStatus('读取商家失败：' + error.message, true);
      });
  }

  function showDialog(title, merchant) {
    state.editing = merchant || null;
    el.title.textContent = title;
    el.name.value = merchant ? merchant.name : '';
    el.error.hidden = true;
    el.error.textContent = '';
    el.save.disabled = false;
    if (typeof el.dialog.showModal === 'function') {
      el.dialog.showModal();
    } else {
      el.dialog.setAttribute('open', 'open');
    }
    // 只打开窗口，不聚焦、不全选商家名
    el.dialog.setAttribute('tabindex', '-1');
    el.dialog.focus({ preventScroll: true });
  }

  function closeDialog() {
    state.editing = null;
    if (el.dialog.open) {
      el.dialog.close();
    } else {
      el.dialog.removeAttribute('open');
    }
  }

  el.add.addEventListener('click', function () {
    // 折叠状态下新增商家时先展开，保存后能直接看到新卡片
    setCollapsed(false, true);
    showDialog('新增商家', null);
  });

  el.cancel.addEventListener('click', closeDialog);

  el.grid.addEventListener('click', function (event) {
    var button = event.target.closest('button[data-action]');
    if (!button) {
      return;
    }
    var id = Number(button.dataset.id);
    var merchant = state.items.filter(function (item) { return item.id === id; })[0];
    if (!merchant) {
      return;
    }
    if (button.dataset.action === 'rename') {
      showDialog('修改商家名称', merchant);
    } else if (button.dataset.action === 'delete') {
      openConfirm(merchant);
    }
  });

  el.form.addEventListener('submit', function (event) {
    event.preventDefault();
    var name = el.name.value.trim();
    var editing = state.editing;
    var payload = editing ? { name: name, version: editing.version } : { name: name };
    var request = editing
      ? api('/api/merchants/' + editing.id, { method: 'PUT', body: JSON.stringify(payload) })
      : api('/api/merchants', { method: 'POST', body: JSON.stringify(payload) });

    el.save.disabled = true;
    request
      .then(function (result) {
        closeDialog();
        return load().then(function () {
          setStatus(editing ? '已改名：' + result.name : '已新增：' + result.name);
        });
      })
      .catch(function (error) {
        var fields = (error.payload && error.payload.fields) || {};
        if (error.payload && error.payload.error === 'version_conflict') {
          closeDialog();
          load().then(function () {
            setStatus('卡片已被改动，已刷新，请重试', true);
          });
          return;
        }
        el.error.textContent = fields.name || error.message;
        el.error.hidden = false;
      })
      .then(function () {
        el.save.disabled = false;
      });
  });

  function openConfirm(merchant) {
    state.deleting = merchant;
    el.confirmText.textContent = '';
    el.confirmText.appendChild(document.createTextNode('确认删除「'));
    var strong = document.createElement('strong');
    strong.textContent = merchant.name;
    el.confirmText.appendChild(strong);
    el.confirmText.appendChild(document.createTextNode('」这张卡片？'));
    el.confirmDelete.disabled = false;
    if (typeof el.confirm.showModal === 'function') {
      el.confirm.showModal();
    } else {
      el.confirm.setAttribute('open', 'open');
    }
    el.confirmCancel.focus();
  }

  function closeConfirm() {
    state.deleting = null;
    if (el.confirm.open) {
      el.confirm.close();
    } else {
      el.confirm.removeAttribute('open');
    }
  }

  el.confirmCancel.addEventListener('click', closeConfirm);

  el.confirmDelete.addEventListener('click', function () {
    var merchant = state.deleting;
    if (!merchant) {
      return;
    }
    el.confirmDelete.disabled = true;
    api('/api/merchants/' + merchant.id + '?version=' + encodeURIComponent(merchant.version), {
      method: 'DELETE'
    })
      .then(function () {
        closeConfirm();
        return load().then(function () {
          setStatus('已删除：' + merchant.name);
        });
      })
      .catch(function (error) {
        closeConfirm();
        setStatus('删除失败：' + error.message, true);
        if (error.status === 409) {
          load();
        }
      })
      .then(function () {
        el.confirmDelete.disabled = false;
      });
  });

  load();
})();
