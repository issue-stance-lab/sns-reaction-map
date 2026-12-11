/* 最初の1画面の投票と「最近の動き」。今の投票（論点×立場）とは別の topic_id に保存する。 */
(function () {
  'use strict';
  var vote = document.querySelector('.fv-vote');
  if (vote) {
    var topic = vote.getAttribute('data-fv-topic');
    var key = 'sns_vote_' + topic + '_my';
    var buttons = vote.querySelectorAll('button[data-fv-choice]');
    var msg = vote.querySelector('.fv-msg');
    var cards = document.querySelectorAll('.fv-reason[data-fv-side]');

    var show = function (button) {
      var against = (button.getAttribute('data-fv-against') || '').split(' ');
      Array.prototype.forEach.call(buttons, function (b) { b.setAttribute('aria-pressed', String(b === button)); });
      Array.prototype.forEach.call(cards, function (card) {
        card.classList.toggle('fv-opposite', against.indexOf(card.getAttribute('data-fv-side')) >= 0);
      });
    };
    var marked = function () {
      return document.querySelector('.fv-reason.fv-opposite') ? '反対側の理由に印を付けました。' : '両側の理由を読めます。';
    };

    Array.prototype.forEach.call(buttons, function (button) {
      button.addEventListener('click', function () {
        if (!window.VoteStore) { show(button); msg.textContent = marked() + '投票は送信できませんでした。'; return; }
        var idx = Number(button.getAttribute('data-fv-choice'));
        show(button);
        window.VoteStore.setBusy(vote, true);
        window.VoteStore.cast({ topicId: topic, choiceIdx: idx, storageKey: key, localValue: { choiceIdx: idx } })
          .then(function (result) {
            msg.textContent = (result.duplicate ? 'この24時間の回答は受け付け済みです。' : '回答を受け付けました。') + marked();
          })
          .catch(function (error) { msg.textContent = marked() + window.VoteStore.friendlyError(error); })
          .then(function () { window.VoteStore.setBusy(vote, false); button.focus(); });
      });
    });

    var restore = function () {
      var saved = window.VoteStore && window.VoteStore.getSaved(key);
      if (saved && buttons[saved.choiceIdx]) { show(buttons[saved.choiceIdx]); msg.textContent = '前に選んだ回答です。' + marked(); }
    };
    if (window.VoteStore) restore(); else window.addEventListener('load', restore);
  }

  var recent = document.querySelector('ul[data-fv-recent]');
  if (recent && window.fetch) {
    fetch('first-view-recent.json').then(function (r) { return r.ok ? r.json() : null; }).then(function (rows) {
      if (!rows || !rows.length) return;
      recent.textContent = '';
      rows.forEach(function (row) {
        var li = document.createElement('li');
        var a = document.createElement('a');
        var small = document.createElement('small');
        a.href = row.href;
        a.textContent = row.title;
        small.textContent = row.note;
        a.appendChild(small);
        li.appendChild(a);
        recent.appendChild(li);
      });
    }).catch(function () {});
  }
})();
