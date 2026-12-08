/* 塑料助剂速查 —— 页面交互。检索逻辑在 additives-core.js，浏览器与 Node 共用。 */
(function () {
  'use strict';

  var core = window.AdditivesCore;
  var $ = function (id) { return document.getElementById(id); };

  var el = {
    q: $('q'),
    clear: $('clear-btn'),
    chips: $('categories'),
    status: $('status'),
    results: $('results'),
    empty: $('empty'),
    emptyText: $('empty-text'),
    emptyAction: $('empty-action'),
    listPane: $('list-pane'),
    detail: $('detail'),
    detailBack: $('detail-back'),
    detailCat: $('detail-cat'),
    detailName: $('detail-name'),
    detailVarieties: $('detail-varieties'),
    detailUses: $('detail-uses'),
    detailSelection: $('detail-selection'),
    detailExample: $('detail-example'),
    detailExampleWrap: document.querySelector('.detail-example'),
    exampleToggle: $('example-toggle'),
    detailNotes: $('detail-notes'),
    quizBtn: $('quiz-btn'),
    viewToggle: $('view-toggle'),
    tables: $('tables'),
    refs: $('refs'),
    refList: $('ref-list'),
    split: document.querySelector('.split'),
    quizDialog: $('quiz-dialog'),
    quizQuestion: $('quiz-question'),
    quizAnswer: $('quiz-answer'),
    quizReveal: $('quiz-reveal'),
    quizClose: $('quiz-close')
  };

  var state = {
    data: null,
    q: '',
    cat: 'all',
    selected: null,
    results: [],
    partial: [],
    view: 'browse'
  };

  function setStatus(text, isError) {
    el.status.textContent = text || '';
    el.status.className = 'status' + (isError ? ' error' : '');
  }

  /* ---------- 分类胶囊 ---------- */

  function renderChips() {
    el.chips.textContent = '';
    var all = { id: 'all', name: '全部', count: state.data.total };
    [all].concat(state.data.categories).forEach(function (category) {
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'chip';
      button.dataset.id = category.id;
      button.setAttribute('aria-pressed', String(state.cat === category.id));
      var label = document.createElement('span');
      label.textContent = category.name;
      var count = document.createElement('span');
      count.className = 'count';
      count.textContent = category.count + ' 项';
      button.appendChild(label);
      button.appendChild(count);
      button.addEventListener('click', function () { setCategory(category.id); });
      el.chips.appendChild(button);
    });
  }

  function setCategory(id) {
    state.cat = id;
    Array.prototype.forEach.call(el.chips.querySelectorAll('.chip'), function (chip) {
      chip.setAttribute('aria-pressed', String(chip.dataset.id === id));
    });
    runSearch();
    syncUrl();
  }

  function categoryName(id) {
    if (id === 'all') { return '全部分类'; }
    var found = state.data.categories.filter(function (c) { return c.id === id; })[0];
    return found ? found.name : '全部分类';
  }

  /* ---------- 检索与结果 ---------- */

  function runSearch() {
    var output = core.search(state.data, { q: state.q, cat: state.cat });
    state.results = output.results;
    state.partial = output.partial;
    renderResults();
  }

  function renderResults() {
    el.results.textContent = '';
    var total = state.results.length;

    if (!total && !state.partial.length) {
      el.empty.hidden = false;
      el.emptyText.textContent = state.q
        ? '没有找到“' + state.q + '”。可改搜品种名、英文缩写或现场问题。'
        : '本分类暂无条目。';
      el.emptyAction.hidden = false;
      if (state.q && state.cat !== 'all') {
        el.emptyAction.textContent = '查看全部分类中的结果';
        el.emptyAction.onclick = function () { setCategory('all'); };
      } else if (state.q) {
        el.emptyAction.textContent = '清空关键词';
        el.emptyAction.onclick = function () { el.q.value = ''; state.q = ''; runSearch(); syncUrl(); };
      } else {
        el.emptyAction.hidden = true;
        el.emptyAction.onclick = null;
      }
      setStatus(state.q ? '无结果' : '0 项');
      return;
    }

    el.empty.hidden = true;
    state.results.forEach(function (entry) {
      el.results.appendChild(renderRow(entry, false));
    });

    if (state.partial.length) {
      var divider = document.createElement('li');
      divider.className = 'result-divider';
      divider.textContent = '部分匹配（未全部命中）';
      el.results.appendChild(divider);
      state.partial.forEach(function (entry) {
        el.results.appendChild(renderRow(entry, true));
      });
    }

    setStatus(
      (state.q ? '“' + state.q + '” ' : '') +
      '命中 ' + total + ' 项' +
      (state.partial.length ? ' · 另有 ' + state.partial.length + ' 项部分匹配' : '') +
      ' · ' + categoryName(state.cat)
    );
    refreshCurrent();
  }

  function renderRow(entry, isPartial) {
    var li = document.createElement('li');
    var button = document.createElement('button');
    button.type = 'button';
    button.className = 'result';
    button.dataset.id = entry.item.id;
    if (isPartial) { button.style.opacity = '0.72'; }

    var title = document.createElement('span');
    title.className = 'result-title';
    var name = document.createElement('span');
    name.textContent = entry.item.name;
    var cat = document.createElement('span');
    cat.className = 'result-cat';
    cat.textContent = entry.item.category_name;
    title.appendChild(name);
    title.appendChild(cat);

    var meta = document.createElement('span');
    meta.className = 'result-meta';
    var hit = document.createElement('span');
    hit.className = 'hit';
    hit.textContent = entry.evidence || '主要用途';
    meta.appendChild(hit);
    if (entry.snippet) { meta.appendChild(document.createTextNode(' · ' + entry.snippet)); }

    button.appendChild(title);
    button.appendChild(meta);
    li.appendChild(button);
    return li;
  }

  function refreshCurrent() {
    Array.prototype.forEach.call(el.results.querySelectorAll('.result'), function (button) {
      if (button.dataset.id === state.selected) { button.setAttribute('aria-current', 'true'); }
      else { button.removeAttribute('aria-current'); }
    });
  }

  /* ---------- 详情 ---------- */

  function highlight(root, query) {
    var tokens = core.tokenize(query).map(core.compact).filter(function (t) { return t.length > 0; });
    if (!tokens.length) { return; }
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    var nodes = [];
    while (walker.nextNode()) { nodes.push(walker.currentNode); }
    nodes.forEach(function (node) {
      var text = node.nodeValue;
      var lowerText = core.lower(text);
      var ranges = [];
      tokens.forEach(function (token) {
        var from = 0;
        while (from < lowerText.length) {
          var at = lowerText.indexOf(token, from);
          if (at < 0) { break; }
          ranges.push([at, at + token.length]);
          from = at + token.length;
        }
      });
      if (!ranges.length) { return; }
      ranges.sort(function (a, b) { return a[0] - b[0]; });
      var merged = [];
      ranges.forEach(function (range) {
        var last = merged[merged.length - 1];
        if (last && range[0] <= last[1]) { last[1] = Math.max(last[1], range[1]); }
        else { merged.push(range.slice()); }
      });
      var fragment = document.createDocumentFragment();
      var cursor = 0;
      merged.forEach(function (range) {
        if (range[0] > cursor) { fragment.appendChild(document.createTextNode(text.slice(cursor, range[0]))); }
        var mark = document.createElement('mark');
        mark.textContent = text.slice(range[0], range[1]);
        fragment.appendChild(mark);
        cursor = range[1];
      });
      if (cursor < text.length) { fragment.appendChild(document.createTextNode(text.slice(cursor))); }
      node.parentNode.replaceChild(fragment, node);
    });
  }

  function showDetail(id, options) {
    var item = state.data._byId[id];
    if (!item) { return; }
    state.selected = id;

    el.detailCat.textContent = item.category_name + ' · 第 ' + item.order + ' 项';
    el.detailName.textContent = item.name;
    el.detailVarieties.innerHTML = item.varieties_html;
    el.detailUses.innerHTML = item.uses_html;
    el.detailSelection.innerHTML = item.selection_html;
    el.detailExample.innerHTML = item.example_html;

    if (core.tokenize(state.q).length) {
      highlight(el.detailVarieties, state.q);
      highlight(el.detailUses, state.q);
      highlight(el.detailSelection, state.q);
      highlight(el.detailExample, state.q);
    }

    var category = state.data.categories.filter(function (c) { return c.id === item.category_id; })[0];
    el.detailNotes.textContent = '';
    if (category && category.notes && category.notes.length) {
      category.notes.forEach(function (html) {
        var p = document.createElement('p');
        p.innerHTML = html;
        el.detailNotes.appendChild(p);
      });
      el.detailNotes.hidden = false;
    } else {
      el.detailNotes.hidden = true;
    }

    var quiz = state.data.quizzes.filter(function (entry) { return entry.item_id === id; })[0];
    el.quizBtn.hidden = !quiz;
    el.quizBtn.dataset.quiz = quiz ? quiz.id : '';

    el.detail.hidden = false;
    el.detailExampleWrap.dataset.collapsed = 'false';
    el.exampleToggle.setAttribute('aria-expanded', 'true');
    document.body.classList.add('showing-detail');
    refreshCurrent();
    syncUrl();

    if (options && options.scroll) {
      el.detail.scrollIntoView({ block: 'start' });
    }
    if (options && options.focus) {
      el.detail.setAttribute('tabindex', '-1');
      el.detail.focus({ preventScroll: true });
    }
  }

  function backToList() {
    document.body.classList.remove('showing-detail');
    state.selected = null;
    refreshCurrent();
    syncUrl();
    el.q.focus({ preventScroll: true });
  }

  /* ---------- 原表 ---------- */

  function renderTables() {
    if (el.tables.dataset.ready === 'true') { return; }
    var headings = ['助剂类别', '常见品种或行业叫法', '主要用途', '选型要点', '实际举例'];
    state.data.categories.forEach(function (category) {
      var heading = document.createElement('h2');
      heading.textContent = category.name;
      var count = document.createElement('span');
      count.className = 'count';
      count.textContent = category.count + ' 项';
      heading.appendChild(count);
      el.tables.appendChild(heading);

      var wrap = document.createElement('div');
      wrap.className = 'table-scroll';
      var table = document.createElement('table');
      table.className = 'raw-table';

      var thead = document.createElement('thead');
      var headRow = document.createElement('tr');
      headings.forEach(function (label) {
        var th = document.createElement('th');
        th.scope = 'col';
        th.textContent = label;
        headRow.appendChild(th);
      });
      thead.appendChild(headRow);
      table.appendChild(thead);

      var tbody = document.createElement('tbody');
      category.item_ids.forEach(function (id) {
        var item = state.data._byId[id];
        var tr = document.createElement('tr');
        [item.name, item.varieties_html, item.uses_html, item.selection_html, item.example_html]
          .forEach(function (cell, index) {
            var td = document.createElement('td');
            if (index === 0) { td.textContent = cell; } else { td.innerHTML = cell; }
            tr.appendChild(td);
          });
        tbody.appendChild(tr);
      });
      table.appendChild(tbody);
      wrap.appendChild(table);
      el.tables.appendChild(wrap);
    });
    el.tables.dataset.ready = 'true';
  }

  function setView(view) {
    state.view = view;
    var isTable = view === 'table';
    el.tables.hidden = !isTable;
    el.split.hidden = isTable;
    el.viewToggle.setAttribute('aria-pressed', String(isTable));
    el.viewToggle.textContent = isTable ? '返回浏览' : '原表';
    if (isTable) { renderTables(); }
  }

  /* ---------- 自测 ---------- */

  function openQuiz() {
    var quizId = el.quizBtn.dataset.quiz;
    var quiz = state.data.quizzes.filter(function (entry) { return entry.id === quizId; })[0];
    if (!quiz) { return; }
    el.quizQuestion.textContent = quiz.question;
    el.quizAnswer.textContent = quiz.answer;
    el.quizAnswer.hidden = true;
    el.quizReveal.hidden = false;
    el.quizDialog.dataset.item = quiz.item_id;
    if (typeof el.quizDialog.showModal === 'function') { el.quizDialog.showModal(); }
    else { el.quizDialog.setAttribute('open', 'open'); }
    el.quizReveal.focus();
  }

  function closeQuiz() {
    if (el.quizDialog.open) { el.quizDialog.close(); }
    else { el.quizDialog.removeAttribute('open'); }
    el.quizBtn.focus();
  }

  el.quizBtn.addEventListener('click', openQuiz);
  el.quizClose.addEventListener('click', closeQuiz);
  el.quizReveal.addEventListener('click', function () {
    el.quizAnswer.hidden = false;
    el.quizReveal.hidden = true;
    var back = document.createElement('button');
    back.type = 'button';
    back.className = 'btn primary';
    back.textContent = '查看原文';
    back.addEventListener('click', function () {
      var target = el.quizDialog.dataset.item;
      closeQuiz();
      showDetail(target, { scroll: true, focus: true });
    });
    el.quizAnswer.appendChild(back);
  });

  /* ---------- 交互 ---------- */

  el.q.addEventListener('input', function () {
    state.q = el.q.value.trim();
    runSearch();
    syncUrl();
  });

  el.q.addEventListener('keydown', function (event) {
    if (event.key === 'Enter') {
      event.preventDefault();
      var first = el.results.querySelector('.result');
      if (first) { showDetail(first.dataset.id, { scroll: true }); }
    }
  });

  el.clear.addEventListener('click', function () {
    el.q.value = '';
    state.q = '';
    runSearch();
    syncUrl();
    el.q.focus();
  });

  el.results.addEventListener('click', function (event) {
    var button = event.target.closest('.result');
    if (!button) { return; }
    showDetail(button.dataset.id, { scroll: true });
  });

  el.detailBack.addEventListener('click', backToList);

  el.exampleToggle.addEventListener('click', function () {
    var collapsed = el.detailExampleWrap.dataset.collapsed === 'true';
    el.detailExampleWrap.dataset.collapsed = String(!collapsed);
    el.exampleToggle.setAttribute('aria-expanded', String(collapsed));
  });

  el.viewToggle.addEventListener('click', function () {
    setView(state.view === 'table' ? 'browse' : 'table');
  });

  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && document.body.classList.contains('showing-detail')) {
      backToList();
      return;
    }
    if (event.key !== '/' || event.metaKey || event.ctrlKey || event.altKey) { return; }
    var target = event.target;
    var tag = target && target.tagName ? target.tagName.toLowerCase() : '';
    if (tag === 'input' || tag === 'textarea' || tag === 'select' || (target && target.isContentEditable)) { return; }
    if (document.querySelector('dialog[open]')) { return; }
    event.preventDefault();
    el.q.focus();
    el.q.select();
  });

  /* ---------- URL ---------- */

  function syncUrl() {
    var params = new URLSearchParams();
    if (state.q) { params.set('q', state.q); }
    if (state.cat !== 'all') { params.set('cat', state.cat); }
    if (state.selected) { params.set('id', state.selected); }
    var query = params.toString();
    window.history.replaceState(null, '', window.location.pathname + (query ? '?' + query : ''));
  }

  function renderReferences() {
    el.refList.textContent = '';
    (state.data.references || []).forEach(function (ref) {
      var li = document.createElement('li');
      var link = document.createElement('a');
      link.href = ref.url;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      link.textContent = ref.title;
      li.appendChild(link);
      el.refList.appendChild(li);
    });
    el.refs.hidden = !(state.data.references && state.data.references.length);
  }

  function boot(data) {
    state.data = core.buildIndex(data);
    var params = new URLSearchParams(window.location.search);
    state.q = (params.get('q') || '').trim();
    state.cat = params.get('cat') || 'all';
    el.q.value = state.q;
    renderChips();
    renderReferences();
    runSearch();
    var openId = params.get('id');
    if (openId && state.data._byId[openId]) {
      showDetail(openId, { scroll: false });
    }
  }

  fetch('/additives/data.json', { credentials: 'same-origin' })
    .then(function (response) {
      if (!response.ok) { throw new Error('HTTP ' + response.status); }
      return response.json();
    })
    .then(boot)
    .catch(function (error) {
      setStatus('加载失败：' + error.message + '，请刷新重试。', true);
    });
})();
