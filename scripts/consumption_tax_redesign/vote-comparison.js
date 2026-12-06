(() => {
  const panel = document.getElementById('tax-vote-comparison');
  const templates = document.getElementById('tax-vote-templates');
  const details = panel.querySelector('[data-tax-vote-details]');
  const number = new Intl.NumberFormat('ja-JP');
  let issueId;

  function track(event, fields = {}) {
    if (typeof window.gtag === 'function') {
      window.gtag('event', event, {
        topic_id: 'consumption-tax-cut', issue_id: issueId, ...fields
      });
    }
  }

  function metric(row, count, total, showPercent) {
    const bar = row.querySelector('meter');
    bar.hidden = !showPercent;
    if (showPercent) bar.value = 100 * count / total;
    row.querySelector('[data-tax-vote-value]').textContent = showPercent
      ? number.format(Math.round(bar.value * 10) / 10) + '%'
      : number.format(count) + '件';
  }

  document.addEventListener('tax-vote:result', ({detail: {issue, focus}}) => {
    issueId = issue.id;
    const template = document.getElementById('tax-vote-' + issueId);
    details.replaceChildren(template.content.cloneNode(true));
    const title = panel.querySelector('h3');
    title.textContent = '選んだ論点「' + issue.k + '」';
    const site = panel.querySelector('.tax-vote-metric');
    const sns = details.querySelector('[data-tax-vote-sns]');
    const total = Number(templates.dataset.voteCount);
    const showPercent = total >= 30;
    metric(site, Number(sns.dataset.taxVoteSite), total, showPercent);
    metric(sns, Number(sns.dataset.taxVoteSns), Number(templates.dataset.opinionCount), showPercent);
    panel.querySelector('[data-tax-vote-notice]').textContent = showPercent
      ? '' : 'まだ投票が少ないため、件数のみ表示';
    panel.hidden = false;
    if (focus) title.focus();
    track('vote_comparison_view');
  });

  panel.addEventListener('click', event => {
    const link = event.target.closest('[data-tax-vote-stance]');
    if (link) track('vote_reason_link_click', {stance_id: link.dataset.taxVoteStance});
  });
})();
