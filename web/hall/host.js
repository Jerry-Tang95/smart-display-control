// The paired player owns the timeline. Guest navigation never sends control commands.
window.Guangda.host = function(onChange) {
  const root = document.querySelector("#hall");
  const entry = document.querySelector("#touchEntry");
  let session, state, request, consumed=0, retryTimer;
  const host={page:"", pending:false, error:"", sync};
  const available=()=>state?.hall?.enabled && ["默认播放","定时播放"].includes(state.mode);

  function close() {
    request?.abort();
    request=null;
    clearTimeout(retryTimer);
    session?.destroy();
    session=null;
    host.page="";
    host.pending=false;
    host.error="";
    entry.hidden=!available();
    entry.disabled=false;
    entry.lastChild.textContent=" 轻触探索 · 广大医院";
    onChange();
  }
  async function open(page) {
    if(!available())return;
    close();
    const controller=new AbortController();
    request=controller;
    host.pending=true;
    entry.disabled=true;
    entry.lastChild.textContent=" 正在打开";
    try {
      const response=await fetch("/api/exhibit",{
        signal:AbortSignal.any([controller.signal, AbortSignal.timeout(5000)])
      });
      if(!response.ok)throw Error();
      const config=await response.json();
      if(request!==controller)return;
      if(config.revision!==state.hall.revision||!available())throw Error();
      entry.hidden=true;
      session=window.Guangda.mount(root,config,{
        report:current=>{host.page=current;onChange()},
        exit:close
      },page);
      host.pending=false;
      onChange();
    }catch{
      if(request!==controller)return;
      close();
      host.error="互动展厅暂不可用，轻触重试";
      entry.lastChild.textContent=" "+host.error;
      onChange();
      retryTimer=setTimeout(close,5000);
    }
  }
  function sync(value) {
    const prior=state;
    state=value;
    if(!available() || prior?.hall?.revision!==value.hall.revision ||
       prior?.cursor!==value.cursor || prior?.paused!==value.paused)close();
    else entry.hidden=!!session;
    const cue=value.cue;
    if(!cue||cue.serial<=consumed||!available())return;
    consumed=cue.serial;
    if(cue.target==="close")close();
    else open(cue.target);
  }
  entry.onclick=()=>{
    if(!document.fullscreenElement)document.documentElement.requestFullscreen().catch(()=>{});
    open("home");
  };
  window.addEventListener("pagehide",close);
  return host;
};
