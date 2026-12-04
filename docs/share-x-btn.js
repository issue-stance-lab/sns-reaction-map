(function(){
  var ogTitle=(document.querySelector('meta[property="og:title"]')||{}).content||document.title;
  var ogUrl=(document.querySelector('meta[property="og:url"]')||{}).content||location.href;

  var share=document.querySelector('.theme-share');
  if(!share) return;

  // 共有URLの正典は topic-modern.js の window.buildShareUrl。
  // 全10ページで topic-modern.js を先に読み込むため通常はそちらが使われる。
  // 以下は読み込み失敗時の保険で、付けるUTMは同じ。
  var buildShareUrl=window.buildShareUrl||function(base,campaign){
    var clean=(base||location.href).split('#')[0];
    return clean+(clean.indexOf('?')===-1?'?':'&')+
      'utm_source=share_button&utm_medium=social&utm_campaign='+campaign;
  };

  var text=ogTitle+'\n#SNS反応まっぷ';
  // 以前は og:url をそのまま渡していたためUTMが付かず、FAB経由の流入を識別できなかった
  var href='https://x.com/intent/tweet?text='+encodeURIComponent(text)+
    '&url='+encodeURIComponent(buildShareUrl(ogUrl,'fab_share'));

  var btn=share.querySelector('[data-share-x]');
  btn.href=href;
  btn.hidden=false;
  btn.addEventListener('click',function(){
    if(window.trackShareClick) window.trackShareClick('fab_share');
  });

  var copy=share.querySelector('button');
  if(navigator.clipboard){
    copy.hidden=false;
    copy.addEventListener('click',async function(){
      var status=share.querySelector('[role="status"]');
      try{
        await navigator.clipboard.writeText(ogUrl);
        status.textContent='リンクをコピーしました';
      }catch(error){
        status.textContent='リンクをコピーできませんでした';
      }
    });
  }
})();
