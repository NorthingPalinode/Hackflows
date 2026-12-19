// The camera canvas remains the original. Never put visitor pixels in the
// reusable scene cache or attach them to the group's notebook.
const $=id=>document.getElementById(id)

export function photoDesk(v){
  const mirror=$('mirror'),desk=$('photoDesk'),canvas=$('dreamImage')
  const draw=$('drawPhoto'),next=$('photoNext'),title=$('photoTitle'),note=$('photoNote')
  const views=$('photoViews'),choice=$('photoChoice')
  const controller=new AbortController()
  const {signal}=controller
  const active=()=>!signal.aborted&&!document.hidden
  function show(mode){
    mirror.dataset.prints=mode
    $('originalPrint').hidden=mode==='dream'
    $('dreamPrint').hidden=mode==='original'
    choice.hidden=true
    views.hidden=false
    for(const button of views.children)button.setAttribute('aria-pressed',String(button.dataset.show===mode))
    next.textContent='继续领礼物'
  }
  function close(){
    if(signal.aborted)return
    controller.abort()
    v.controller.signal.removeEventListener('abort',close)
    canvas.width=canvas.height=1
    desk.hidden=views.hidden=$('dreamPrint').hidden=true
    $('originalPrint').hidden=$('studioCaption').hidden=false
    $('viewfinder').setAttribute('aria-label','本轮同框预览')
    delete mirror.dataset.prints
  }
  v.controller.signal.addEventListener('abort',close,{once:true})
  $('viewfinder').setAttribute('aria-label','原始合影')
  $('studioCaption').hidden=true
  mirror.dataset.prints='offer'
  desk.hidden=choice.hidden=false
  draw.hidden=true
  next.textContent='继续领礼物'
  title.textContent=v.demo?'正在打开样片':'原片已定格'
  note.textContent=v.demo?'彩排使用预先生成的插画。':
    '正在把游客和'+v.person.name+'放进同一幅温暖、统一风格的青岛合影。'
  next.addEventListener('click',()=>v.send?.('skip'),{signal})
  for(const button of views.children){
    button.addEventListener('click',()=>show(button.dataset.show),{signal})
  }

  async function load(url,options){
    try{
      const deadline=performance.now()+(v.demo?3000:90000)
      let response
      do{
        response=await fetch(url,{...options,signal:AbortSignal.any([signal,AbortSignal.timeout(v.demo?3000:90000)])})
        if(response.status!==202)break
        await new Promise(resolve=>setTimeout(resolve,1200))
      }while(active()&&performance.now()<deadline)
      if(!response.ok)throw Error('Portrait unavailable')
      const image=await createImageBitmap(await response.blob())
      try{
        if(!active())return false
        canvas.width=image.width
        canvas.height=image.height
        canvas.getContext('2d').drawImage(image,0,0)
        show('pair')
        return true
      }finally{image.close()}
    }catch{
      if(active()){
        mirror.dataset.prints='failed'
        title.textContent='原片还在这里'
        note.textContent='这次没能画好 AI 合影。可以用手机拍下原片，礼物照常领取。'
        next.textContent='继续领礼物'
      }
      return false
    }
  }
  function generate(jpeg){
    mirror.dataset.prints='original'
    $('originalPrint').hidden=false
    $('dreamPrint').hidden=true
    choice.hidden=true
    views.hidden=true
    draw.hidden=true
    title.textContent='正在合成温馨合影'
    note.textContent='原片已经保留。合成完成后，两张合影会一起展示。'
    next.textContent='继续领礼物'
    const body={id:v.id,session:v.session,consent:true}
    if(jpeg)body.jpeg=jpeg
    return load('/api/seedream',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(body)})
  }
  return {close,active,generate,sample:()=>load('/scenes/seedream-'+v.person.key+'.jpg')}
}
