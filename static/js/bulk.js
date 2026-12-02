(function(){var f=document.querySelector('[data-bulk]');if(!f)return;var c=f.querySelector('[data-bulk-count]'),b=f.querySelector('[data-bulk-go]'),all=f.querySelector('[data-bulk-all]');
function u(){var n=f.querySelectorAll('input[name=ids]:checked').length;c.textContent=n?('محدد: '+n):'لم يُحدد أحد';b.disabled=!n;}
f.addEventListener('change',function(e){if(e.target===all){f.querySelectorAll('input[name=ids]').forEach(function(x){x.checked=all.checked;});}u();});
var r=f.querySelector('[data-bulk-reason]');
f.addEventListener('change',function(e){if(e.target===f.bulk_action&&r){var l=f.bulk_action.value==='status:lost';r.hidden=!l;r.required=l;if(!l)r.value='';}});
f.addEventListener('submit',function(e){if(!f.bulk_action.value){e.preventDefault();return;}if(r&&f.bulk_action.value==='status:lost'&&!r.value){e.preventDefault();r.focus();}});})();
