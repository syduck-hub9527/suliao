/* 塑料助剂速查的检索内核：浏览器与 Node 共用，不依赖 DOM。 */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  } else {
    root.AdditivesCore = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  function nfkc(text) {
    var value = String(text == null ? '' : text);
    return value.normalize ? value.normalize('NFKC') : value;
  }

  function lower(text) {
    return nfkc(text).toLowerCase();
  }

  function compact(text) {
    return lower(text).replace(/[\s\u3000]+/g, '').replace(/[-‐‑‒–—―−－_]/g, '');
  }

  function tokenize(query) {
    return lower(query).split(/[\s\u3000]+/).filter(Boolean);
  }

  function buildIndex(data) {
    data._byId = {};
    data._scenes = (data.scenes || []).map(function (scene) {
      return { key: compact(scene.term), term: scene.term, ids: scene.ids, note: scene.note };
    });
    (data.items || []).forEach(function (item) {
      data._byId[item.id] = item;
      item._codes = (item.codes || []).map(compact).filter(Boolean);
      item._aliasList = (item.aliases || []).map(function (term) {
        return { key: compact(term), term: term };
      });
      item._aliasKeys = item._aliasList.map(function (alias) { return alias.key; });
      item._blob = compact([
        item.name,
        item.category_name,
        item.varieties_text,
        item.uses_text,
        item.selection_text,
        item.example_text,
        (item.codes || []).join(' '),
        (item.aliases || []).join(' ')
      ].join(' '));
    });
    return data;
  }

  function tokenScore(item, token) {
    var t = compact(token);
    if (!t) { return null; }
    if (compact(item.name) === t) { return { score: 100, field: '名称', term: item.name }; }
    var alias = item._aliasKeys.indexOf(t);
    if (alias >= 0) { return { score: 94, field: '别名', term: item._aliasList[alias].term }; }
    if (item._codes.indexOf(t) >= 0) { return { score: 92, field: '品种/牌号', term: token.trim() }; }
    var nameKey = compact(item.name);
    if (nameKey.indexOf(t) === 0) { return { score: 86, field: '名称前缀', term: item.name }; }
    if (nameKey.indexOf(t) > 0) { return { score: 78, field: '名称', term: item.name }; }
    for (var i = 0; i < item._codes.length; i += 1) {
      if (item._codes[i].indexOf(t) === 0) {
        return { score: 70, field: '牌号前缀', term: item.codes[i] };
      }
    }
    if (item._blob.indexOf(t) >= 0) { return { score: 46, field: '正文', term: token.trim() }; }
    return { score: 0, field: '', term: '' };
  }

  function sceneHit(data, query, item) {
    var q = compact(query);
    if (q.length < 2) { return null; }
    var hits = data._scenes.filter(function (scene) {
      return scene.ids.indexOf(item.id) >= 0 && q.indexOf(scene.key) >= 0;
    });
    return hits.length ? hits[0] : null;
  }

  function snippet(item, term) {
    var fields = [item.selection_text, item.example_text, item.uses_text, item.varieties_text];
    var needle = lower(term);
    for (var i = 0; i < fields.length; i += 1) {
      var text = String(fields[i] || '');
      var pos = needle ? lower(text).indexOf(needle) : -1;
      if (pos >= 0) {
        var start = Math.max(0, pos - 26);
        var end = Math.min(text.length, pos + needle.length + 54);
        return (start > 0 ? '…' : '') + text.slice(start, end) + (end < text.length ? '…' : '');
      }
    }
    var uses = String(item.uses_text || '');
    return uses.slice(0, 90) + (uses.length > 90 ? '…' : '');
  }

  function search(data, options) {
    var query = (options && options.q) || '';
    var category = (options && options.cat) || 'all';
    var tokens = tokenize(query);
    var full = [];
    var partial = [];

    Object.keys(data._byId).forEach(function (id) {
      var item = data._byId[id];
      if (category !== 'all' && item.category_id !== category) { return; }

      if (!tokens.length) {
        full.push({ item: item, score: 0, evidence: '', snippet: String(item.uses_text || '').slice(0, 90) });
        return;
      }

      var scene = sceneHit(data, query, item);
      var scored = tokens.map(function (token) { return tokenScore(item, token); });
      var whole = compact(query);
      var wholeHit = whole.length >= 3 ? tokenScore(item, whole) : null;
      var matched = scored.filter(function (s) { return s && s.score > 0; }).length;
      var allMatched = matched === tokens.length || (wholeHit && wholeHit.score >= 92);

      if (!allMatched && !scene) {
        if (matched > 0) {
          partial.push({
            item: item,
            score: matched,
            matched: matched,
            evidence: '部分匹配 ' + matched + '/' + tokens.length,
            snippet: snippet(item, query)
          });
        }
        return;
      }

      var best = scored.reduce(function (acc, s) {
        if (!s) { return acc; }
        return !acc || s.score > acc.score ? s : acc;
      }, null);
      if (wholeHit && (!best || wholeHit.score > best.score)) { best = wholeHit; }

      var score = scene
        ? Math.max(88, best ? best.score : 0)
        : Math.min.apply(null, scored.map(function (s) { return s ? s.score : 0; }));
      if (!scene && wholeHit) { score = Math.max(score, wholeHit.score); }

      var evidence = scene
        ? '命中场景：' + scene.term
        : best
          ? '命中' + best.field + (best.term ? '：' + best.term : '')
          : '';
      var term = scene ? scene.term : (best ? best.term : query);

      full.push({ item: item, score: score, evidence: evidence, snippet: snippet(item, term) });
    });

    full.sort(function (a, b) {
      return b.score !== a.score ? b.score - a.score : a.item.order - b.item.order;
    });
    partial.sort(function (a, b) {
      return b.matched !== a.matched ? b.matched - a.matched : a.item.order - b.item.order;
    });

    return { results: full, partial: partial };
  }

  return {
    nfkc: nfkc,
    lower: lower,
    compact: compact,
    tokenize: tokenize,
    buildIndex: buildIndex,
    search: search
  };
});
