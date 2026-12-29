/* 消費税減税ページ：投票後に「選んだ論点が、収集した投稿で語られた割合」を出すカード。
   読むだけ。投票の送信・保存・件数には触れない（既存の tax-vote:result の合図を聞くだけ）。
   母数が小さいとき・取得に失敗したときは何も出さない。 */
(function () {
  var DATA_URL = 'data/themes/consumption-tax-cut.json';
  var MIN_TOTAL = 300, MIN_ISSUE = 30;
  // カードに出す論点名は、投票ボタンの名前と同じ言葉にする（公開データの名前とは少し違う）。「その他」は投稿の区分名なので公開データのまま。
  // ページの投票スクリプトの VOTE_ISSUES と同じ。tests/test_consumption_tax_minority_card.py が突き合わせる
  var LABELS = {
    'consumption-tax-cut-political-trust': '公約・政治不信',
    'consumption-tax-cut-effect': '減税の効果',
    'consumption-tax-cut-scope': '対象範囲',
    'consumption-tax-cut-finance-welfare': '財源・社会保障',
    'consumption-tax-cut-alternatives': '給付との比較',
    'consumption-tax-cut-business-burden': '事業者の負担'
  };
  function labelOf(i) { return LABELS[i.id] || i.label; }
  var cache = null, token = 0;
  function load() {
    if (!cache) cache = fetch(DATA_URL, { credentials: 'omit' }).then(function (r) {
      if (!r.ok) throw new Error(r.status); return r.json();
    });
    return cache;
  }
  function pct(n, t) { return (Math.round(n / t * 1000) / 10).toFixed(1); }
  function el(tag, text, cls) {
    var e = document.createElement(tag);
    if (text != null) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }
  function slot() {
    var result = document.getElementById('vote-result');
    if (!result) return null;
    var c = document.getElementById('minority-card');
    if (!c) {
      c = el('div', null, 'mc');
      c.id = 'minority-card';
      var before = document.getElementById('share-x');
      before && before.parentNode === result ? result.insertBefore(c, before) : result.appendChild(c);
    }
    return c;
  }
  function render(issueId) {
    var host = slot(), mine = ++token;
    if (!host) return;
    host.textContent = '';
    load().then(function (d) {
      if (mine !== token) return; // 続けて投票し直したとき、古い結果で重ねて描かない
      var issues = d.issues || [];
      var total = Number(d.opinion_count);
      var me = issues.filter(function (i) { return i.id === issueId; })[0];
      if (!me || !(total >= MIN_TOTAL) || !(me.count >= MIN_ISSUE)) return;
      var p = d.collection_period || {};
      if (!p.start || !p.end) return;
      var named = issues.filter(function (i) { return i.kind !== 'other'; }).sort(function (a, b) { return b.count - a.count; });
      var top = Math.max.apply(null, issues.map(function (i) { return i.count; }));
      var rank = named.indexOf(me) + 1;
      host.appendChild(el('h3', '投稿で語られた割合'));
      var line = me.kind === 'other'
        ? '「' + labelOf(me) + '」にまとめた投稿は、収集した意見' + total.toLocaleString() + '件のうち' + me.count.toLocaleString() + '件（' + pct(me.count, total) + '%）でした。'
        : 'あなたが選んだ「' + labelOf(me) + '」は、収集した意見' + total.toLocaleString() + '件のうち' + me.count.toLocaleString() + '件（' + pct(me.count, total) + '%）で語られていました。論点' + named.length + '区分のうち、件数の多い順で' + rank + '番目です。';
      host.appendChild(el('p', line, 'mc-lead'));
      var ul = el('ul', null, 'mc-rows');
      issues.slice().sort(function (a, b) { return (a.kind === 'other') - (b.kind === 'other') || b.count - a.count; }).forEach(function (i) {
        var li = el('li', null, i === me ? 'me' : '');
        li.appendChild(el('span', labelOf(i) + (i === me ? '（選択）' : '')));
        var bar = el('span', null, 'mc-bar'), fill = el('i');
        fill.style.width = (i.count / top * 100) + '%'; // 棒の長さは最大の論点を100%にした比べ方。割合は右の数字
        bar.appendChild(fill); li.appendChild(bar);
        li.appendChild(el('span', pct(i.count, total) + '%'));
        ul.appendChild(li);
      });
      host.appendChild(ul);
      host.appendChild(el('p', '収集期間 ' + p.start + '〜' + p.end + '。母数は収集した投稿の意見' + total.toLocaleString() +
        '件で、1件の投稿が語る論点は主なもの1つです。割合の大小は、意見の正しさや重みを表しません。世論調査ではありません。サイト参加者の投票は件数が少ないため、ここには使っていません。', 'mc-note'));
    }).catch(function () { host.textContent = ''; });
  }
  document.addEventListener('tax-vote:result', function (e) {
    var issue = e.detail && e.detail.issue;
    if (issue && issue.id) render(issue.id);
  });
})();
