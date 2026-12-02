/* مزامنة المظهر مع الموقع العام: مفتاح واحد aqarat-theme، وقيمة صريحة light/dark دائماً (بدون auto) */
(function(){
  var d=document.documentElement,t=null;
  try{t=localStorage.getItem("aqarat-theme");if(t!=="dark"&&t!=="light"){t=localStorage.getItem("theme")}}catch(e){}
  if(t!=="dark"&&t!=="light"){t=(window.matchMedia&&window.matchMedia("(prefers-color-scheme: dark)").matches)?"dark":"light"}
  d.setAttribute("data-theme",t);
  try{localStorage.setItem("theme",t);localStorage.setItem("aqarat-theme",t)}catch(e){}
  document.addEventListener("click",function(e){
    var button=e.target.closest&&e.target.closest(".theme-toggle");
    if(!button)return;
    e.preventDefault();
    e.stopImmediatePropagation();
    var next=d.getAttribute("data-theme")==="dark"?"light":"dark";
    d.setAttribute("data-theme",next);
  },true);
  new MutationObserver(function(){
    var v=d.getAttribute("data-theme");
    if(v==="auto"){v=(window.matchMedia&&window.matchMedia("(prefers-color-scheme: dark)").matches)?"dark":"light";d.setAttribute("data-theme",v);return}
    if(v==="dark"||v==="light"){try{localStorage.setItem("aqarat-theme",v);localStorage.setItem("theme",v)}catch(e){}}
  }).observe(d,{attributes:true,attributeFilter:["data-theme"]});
})();
