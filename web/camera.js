// Foreground only. Save/print uses an independent, consent-gated frame path.
const mini=document.getElementById('mini')
const windowCanvas=document.getElementById('monitor')
const ctx=windowCanvas.getContext('2d')
const label=document.getElementById('monitorLabel')

export function camera(v,phase) {
  let stopped=false,serial=0,last=0,expired=0,reopened=0
  const here=()=>!stopped&&!v.controller.signal.aborted&&!document.hidden
  const arranging=()=>v.studio && ['invite','offer'].includes(phase())
  function clear(){
    clearTimeout(expired)
    last=0
    windowCanvas.width=1
    windowCanvas.height=1
    mini.classList.remove('receiving')
    label.textContent='连接镜头中'
    if(arranging()){
      v.studio.reset()
      document.getElementById('studioCaption').textContent='正在等待画面'
    }
  }
  function show(){
    if(here() && last && performance.now()-last<740 && arranging()){
      v.studio.paint(windowCanvas)
      document.getElementById('studioCaption').textContent='实时同框'
    }
  }
  async function read(){
    if(!here())return
    const start=performance.now()
    let delay=0
    try{
      const response=await fetch('/api/view/'+v.id+'?n='+serial,{
        cache:'no-store',signal:AbortSignal.any([v.controller.signal,AbortSignal.timeout(1500)])})
      if(!response.ok)throw Error('No preview')
      const packet=await response.json()
      if(!here())return
      if(packet.closed){
        // The preview worker went away (board hiccup). Ask for a fresh view instead of
        // leaving the whole visit without a camera; give up quietly after a few tries.
        clear()
        label.textContent='镜头重新连接中'
        if(++reopened>4){label.textContent='镜头未连接';return}
        setTimeout(reopen,900*reopened)
        return
      }
      reopened=0
      if(packet.jpeg){
        serial=packet.serial
        const bytes=Uint8Array.from(atob(packet.jpeg),x=>x.charCodeAt(0))
        const frame=await createImageBitmap(new Blob([bytes],{type:'image/jpeg'}))
        try{
          if(here() && performance.now()-start<730){
            if(windowCanvas.width!==frame.width || windowCanvas.height!==frame.height){
              windowCanvas.width=frame.width
              windowCanvas.height=frame.height
            }
            ctx.drawImage(frame,0,0)
            mini.classList.add('receiving')
            label.textContent='本机实时画面'
            last=performance.now()
            clearTimeout(expired)
            expired=setTimeout(clear,750)
            show()
          }
        }finally{frame.close()}
      }else if(packet.waiting)delay=65
    }catch{
      if(!here())return
      clear()
      delay=230
    }
    if(here())setTimeout(read,delay)
  }
  async function reopen(){
    if(!here())return
    try{
      for(let attempt=0;attempt<12&&here();attempt++){
        const response=await fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},
          signal:AbortSignal.any([v.controller.signal,AbortSignal.timeout(4000)]),
          body:JSON.stringify({id:v.id,session:v.session,action:'view'})})
        if(response.status===409){await new Promise(r=>setTimeout(r,150));continue}
        const result=response.ok?await response.json():null
        if(result?.event==='view'){serial=0;read();return}
        break
      }
    }catch{}
    if(here())label.textContent='镜头未连接'
  }
  function close(){
    if(stopped)return
    stopped=true
    clear()
    mini.hidden=true
    document.body.removeAttribute('data-view')
    fetch('/api/action',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json'},
      body:JSON.stringify({id:v.id,session:v.session,action:'unview'})}).catch(()=>{})
  }
  mini.hidden=false
  document.body.dataset.view='true'
  clear()
  read()
  return {show,close}
}
