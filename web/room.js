import { ambience } from './effects.js'
import { picture, saveCanvas, travelPage, finale, collection } from './ticket.js'
import { camera } from './camera.js'
import { studio } from './studio.js'
import { initSound, toggleSound, sound } from './sound.js'
import { album, facade, steps, knowledge, icon, target, handDots, worldPath, portraitPath } from './graphics.js'

const $=id=>document.getElementById(id)
const body=document.body
const params=new URLSearchParams(location.search)
const motion=matchMedia('(prefers-reduced-motion: reduce)')
const effects=ambience($('fx'))
const visual=import('./actor.js').then(m=>m.stage($('model'),$('actor'))).catch(()=>null)
const cancelled=Symbol('cancelled')
const titles={demo:'自动彩排 · 无采集',manual:'手动彩排 · 无采集',desktop:'本机互动',board:'松果 CAM'}
let station,actors,visit,paused,group,auto=false,speed=1,nextKey,phase='boot',noticeTimer,typing
const label=()=>titles[station.mode==='demo'&&!auto?'manual':station.mode]
const fresh=()=>({id:crypto.randomUUID(),met:[],stamps:{},cards:[],next:null})

function resize(){
  $('stage').style.zoom=Math.min(innerWidth/1920,innerHeight/1200)
}
resize()
addEventListener('resize',resize)
function source(text,live=false){
  $('source').textContent=text
  body.dataset.live=String(live)
}
function toast(message){
  clearTimeout(noticeTimer)
  $('notice').textContent=message
  $('notice').hidden=false
  noticeTimer=setTimeout(()=>$('notice').hidden=true,2200)
}
function play(event){
  if(speed===1)sound(event,visit?.person?.key)
}
function enter(name,index){
  phase=name
  body.dataset.phase=name
  body.dataset.layout=['fact','action'].includes(name)?'compact':'regular'
  const preview=!!visit?.camera&&['invite','offer'].includes(name)
  const studio=preview||['pose','countdown','postcard'].includes(name)
  body.toggleAttribute('data-arranging',preview)
  if(preview)visit.camera.show()
  body.toggleAttribute('data-studio',studio)
  $('door').hidden=!['door','opening','return','paused'].includes(name)
  $('stageTouch').hidden=$('welcome').hidden=name!=='door'
  $('notebook').hidden=!['stamp','finale'].includes(name)
  $('notebook').classList.remove('zoomCode')
  if($('notebook').hidden)$('notebook').replaceChildren()
  $('mini').hidden=!visit?.camera||studio||['offer','stamp','finale','return','opening'].includes(name)
  $('mirror').hidden=!studio
  $('countdown').hidden=name!=='countdown'
  $('photoSave').hidden=true // Visitor photos are never written to the kiosk's disk.
  $('heading').hidden=!['intro','greeting'].includes(name)
  $('dialogue').hidden=(studio&&name!=='invite')||['opening','stamp','door','return','finale','paused'].includes(name)
  $('slip').hidden=name!=='answer'
  if($('slip').hidden)$('said').textContent=''
  $('listening').hidden=name!=='listen'
  if(name!=='listen')$('words').textContent=''
  $('card').hidden=name!=='fact'
  $('action').hidden=name!=='action'
  $('consent').hidden=name!=='offer'
  $('steps').hidden=index==null
  if(index!=null)steps(index,visit.round)
  if(name!=='listen')delete body.dataset.hearing
  $('album').hidden=name==='paused'
  effects(name,visit?.person,speed)
  actors?.cue(name)
}
function check(v){
  if(v!==visit||v.controller.signal.aborted)throw cancelled
}

function post(v,action,extra={},options={}){
  return fetch('/api/action',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({id:v.id,session:v.session,action,...extra}),...options})
}
function release(v,action){
  return post(v,action,{},{keepalive:true}).catch(()=>{})
}
async function request(v,action,extra={},ms=9000,operation){
  const limit=AbortSignal.timeout(ms)
  const signal=AbortSignal.any([v.controller.signal,limit,...(operation?[operation]:[])])
  while(true){
    check(v)
    const response=await post(v,action,extra,{signal})
    check(v)
    if(response.status===409){
      // The previous worker may still be relinquishing the device. A retry must
      // never replace this step's keyboard handler or reopen a skipped sensor.
      await new Promise(done=>setTimeout(done,125))
      signal.throwIfAborted()
      continue
    }
    if(!response.ok)throw Error(action+' / '+response.status)
    const data=await response.json()
    check(v)
    return data
  }
}

// A sensor, skip key and timer compete for one step. No stale poll may touch the next one.
function step(v,ms,{op,extra,skip,tick,feedback}={}){
  check(v)
  const signal=v.controller.signal
  return new Promise((resolve,reject)=>{
    let active=true,timeout,interval,poll,serial=0
    const worker=op?new AbortController():null
    const start=performance.now()
    const abort=()=>finish(null,true)
    function finish(value,aborted=false,completed=false){
      if(!active)return
      active=false
      signal.removeEventListener('abort',abort)
      clearTimeout(timeout);clearInterval(interval);clearTimeout(poll);clearTimeout(v.frameExpiry)
      if(skip)v.send=null
      worker?.abort()
      if(worker&&!completed)release(v,'cancel')
      if(aborted)reject(cancelled)
      else resolve(value)
    }
    async function read(){
      try{
        const response=await fetch('/api/feedback/'+v.id+'?n='+serial,{
          cache:'no-store',signal:AbortSignal.any([worker.signal,AbortSignal.timeout(1650)])})
        const packet=await response.json()
        if(!active)return
        if(packet.serial)serial=packet.serial
        await feedback?.(packet,()=>active&&!document.hidden)
      }catch{
        if(active&&op==='booth')pauseMirror(v,true)
      }
      if(active)poll=setTimeout(read,op==='booth'?45:105)
    }
    signal.addEventListener('abort',abort,{once:true})
    if(skip)v.send=event=>finish({event:event??skip})
    if(ms)timeout=setTimeout(()=>finish({event:'timeout'}),ms/(op?1:speed))
    if(tick)interval=setInterval(()=>tick((performance.now()-start)*speed),Math.max(16,85/speed))
    if(op){
      poll=setTimeout(read,66)
      request(v,op,extra,ms+1200,worker.signal).then(result=>finish(result,false,true)).catch(()=>finish({event:'unavailable'}))
    }
  })
}
const wait=(v,ms,skip=false)=>step(v,ms,{skip:skip?'skip':null})

function stop(){
  if(visit){
    clearTimeout(visit.expiry);clearTimeout(visit.single)
    visit.controller.abort()
    visit.camera?.close()
    visit.studio?.dispose()
    if(visit.viewPending)release(visit,'unview')
    visit=null
  }
  cancelAnimationFrame(typing)
  actors?.hide()
  $('actor').hidden=true
  $('viewfinder').width=$('viewfinder').height=1
  $('photoSave').onclick=null
  $('notice').hidden=true
  $('checks').replaceChildren()
  $('line').replaceChildren()
  $('line').removeAttribute('aria-label')
  $('card').replaceChildren()
  delete $('card').dataset.card
  delete body.dataset.key
}
function reset(start=true){
  if(group)release({id:visit?.id||paused?.id||crypto.randomUUID(),session:group.id},'reset')
  stop()
  group=fresh()
  nextKey=null;paused=null
  $('collection').replaceChildren()
  if(start)cycle()
}

function hit(n,quiet=false){
  if(n&&!quiet)play('knock')
  for(const [i,d] of [...$('knocks').children].entries())d.classList.toggle('active',i<n)
  $('caption').textContent=n===1?'听到一次，再敲一下':visit.welcome
}
function knock(){
  const v=visit
  if(phase!=='door'||!v?.send)return
  clearTimeout(v.single)
  if(v.knocked){
    hit(2);v.send('tap')
  }else{
    hit(1);v.knocked=true
    v.single=setTimeout(()=>{v.knocked=false;hit(0)},1900)
  }
}

async function setupCamera(v){
  if(!v.demo&&station.preview&&station.online&&!v.noCamera&&!v.photoStarted){
    v.viewPending=true
    const result=await request(v,'view').catch(()=>null)
    check(v)
    v.viewPending=false
    if(result?.event==='view')v.camera=camera(v,()=>phase)
    else release(v,'unview')
  }
}

async function door(v,instant){
  facade(station,group);album(station,group)
  v.welcome=v.demo&&!auto?'轻触门环，或按两次空格':'站到门前，轻敲桌面两下'
  $('doorHint').textContent=group.next?'继续串门 · 90 秒无人敲门后清空本组手账':'一次遇见一位住客 · 约 4 分钟 · 一至三人一起'
  hit(0)
  enter('door')
  source(label())
  if(group.met.length){
    group.expires??=Date.now()+90000
    v.expiry=setTimeout(()=>reset(),Math.max(0,group.expires-Date.now()))
    await request(v,'outside')
  }
  if(!v.demo&&!station.online){
    if(station.canConnect)await request(v,'connect',{},12000).catch(()=>{})
    check(v)
    const info=await stationInfo()
    check(v);station=info
  }
  await setupCamera(v)
  check(v)
  for(;;){
    const live=!v.demo&&station.online
    const automatic=v.demo&&auto
    if(live)source(label()+' · 正在准备麦克风')
    else if(!v.demo)source('设备暂不可用 · 可轻触门环两次')
    const delay=instant?240:group.next?7300:5400
    const result=await step(v,live?105500:automatic?delay:v.demo?0:9500,{
      op:live?'listen':null,skip:'tap',
      tick:automatic?elapsed=>{
        if(elapsed>=delay-620&&!v.knocked){hit(1);v.knocked=true}
      }:null,
      feedback:({marker})=>{
        if(marker)source(label()+' · 正在听敲门声',true)
        if(!v.knocked)hit(marker==='first'?1:0,true)
      }
    })
    check(v)
    if(result.event==='open'||result.event==='tap'||automatic){
      clearTimeout(v.expiry);clearTimeout(v.single);group.expires=null
      hit(2,!automatic)
      if(result.event==='open')return result
      const key=nextKey;nextKey=null
      return request(v,result.event==='tap'?'tap':'demo',key?{resident:key}:{})
    }
    if(result.event==='unavailable'||!live&&!v.demo){
      source('设备暂不可用 · 正在重新连接')
      if(v.camera){v.camera.close();v.camera=null}
      if(station.canConnect)await request(v,'connect',{},12000).catch(()=>{})
      check(v)
      const info=await stationInfo()
      check(v);station=info
      if(station.online)await setupCamera(v)
      if(result.event==='unavailable')await wait(v,1200)
    }
  }
}

const emphasis=/金顶小亭子|蓝毛|老厂房|五月的风|五四运动|五四广场|海豹道士|小青岛|一千一百三十二米|红色的风|十多万只|国家一级保护动物|斑海豹|穿墙术|崂山云签|琴岛|麦芽汽水|麦浪金章|栈桥飞羽|五月风笺|豆沙包|油条|八大关|奥帆中心|红嘴鸥|回澜阁|一百二十多岁/
const segmenter=typeof Intl.Segmenter==='function'?new Intl.Segmenter('zh',{granularity:'word'}):null
const closing=/^[，。！？、；：”’）》」』…—～,.!?;:)]+$/u, opening=/^[“‘（《「『(]+$/u
function words(text,keep){
  // Names and key phrases (the emphasis list) are never split across lines.
  const split=s=>segmenter?Array.from(segmenter.segment(s),x=>x.segment):Array.from(s)
  const parts=[]
  let at=0
  for(const hit of text.matchAll(keep)){
    parts.push(...split(text.slice(at,hit.index)),hit[0])
    at=hit.index+hit[0].length
  }
  parts.push(...split(text.slice(at)))
  const out=[]
  let carry=''
  for(const part of parts){
    // Punctuation and sentence-final particles (吧、啦、呀…) never start a line on their own.
    if((closing.test(part)||/^[吧啦呀呢吗哦了啊嘛哟喽][，。！？、…!?]*$/u.test(part))&&out.length)out[out.length-1]+=part
    else if(opening.test(part))carry+=part
    else{out.push(carry+part);carry=''}
  }
  if(carry)out.push(carry)
  return out
}
function writeLine(v,text,question=false){
  const line=$('line')
  cancelAnimationFrame(typing)
  line.replaceChildren()
  line.setAttribute('aria-label',text)
  $('dialogue').classList.toggle('question',question)
  $('speaker').textContent=question?(v.person.rounds[v.round].kind==='quiz'?'考考你':v.person.name+'问你'):v.person.name
  const m=emphasis.exec(text)
  const glyphs=[]
  let offset=0
  // Lines break only between words; punctuation stays with the word before it.
  for(const word of words(text,new RegExp(emphasis.source,'g'))){
    const box=document.createElement('span')
    box.className='w'
    for(const ch of word){
      const bright=m&&offset>=m.index&&offset<m.index+m[0].length
      const el=document.createElement(bright?'mark':'span')
      el.textContent=ch;el.className='waiting';el.setAttribute('aria-hidden','true')
      box.append(el);glyphs.push(el)
      offset+=ch.length
    }
    line.append(box)
  }
  const start=performance.now()
  let count=0
  function reveal(now){
    const n=motion.matches?glyphs.length:Math.min(glyphs.length,1+Math.floor((now-start)*.03*speed))
    while(count<n){
      if(count)glyphs[count-1].className=''
      glyphs[count].className=count===glyphs.length-1?'':'typing'
      count++
    }
    if(count<glyphs.length)typing=requestAnimationFrame(reveal)
  }
  reveal(start)
}
const dwell=text=>Math.max(2800,1200+Array.from(text).length*200)
async function say(v,name,index,text=v.person.lines[name]){
  check(v)
  enter(name,index)
  writeLine(v,text,name==='ask')
  await wait(v,dwell(text),true)
  check(v)
}

async function welcome(v){
  const person=v.person=station.script[v.arrival.resident], key=person.key
  body.dataset.key=key
  $('land').src=worldPath(key)
  $('portrait').src=portraitPath(key)
  $('who').textContent=person.name;$('place').textContent=person.place
  $('actor').hidden=false
  album(station,group,key)
  actors?.show(key,speed)
  enter('opening');play('open')
  if(v.introduced){
    source(label())
    return
  }
  if(!v.demo)source(v.noCamera?'镜头已停用':label()+' · 人数检测，不拍照',!v.noCamera)
  const [result]=await Promise.all([
    v.noCamera?null:step(v,11000,{op:'party'}),
    wait(v,motion.matches?140:2240)
  ])
  check(v)
  v.party=result?.count||0
  source(v.demo?label():v.party?label()+' · '+v.party+' 人同行':'本机对白')
  const greeting=v.arrival.from?'from.'+v.arrival.from:'hello'
  await say(v,'greeting',0,result?.opening?.text||person.lines[greeting])
  await say(v,'intro',0)
  v.introduced=true
}

function listenFeedback(v,{marker,heard,level,elapsed,parts}){
  if(!marker)return
  body.dataset.hearing=marker
  const thinking=marker==='thinking'
  const another=v.party>1&&(parts||0)<v.party
  $('listening').classList.toggle('idle',thinking)
  $('listenTitle').textContent=thinking?'让我想一想…':marker==='next'&&another?'下一位想说什么？':marker==='speaking'?'我在听，慢慢说':'轮到你说啦'
  $('words').textContent=(heard||'').slice(0,30)
  $('timeLeft').style.width=Math.max(0,100*(1-(elapsed||0)/22000))+'%'
  for(const [i,bar] of [...$('wave').children].entries()){
    const a=.23+.77*Math.abs(Math.sin(i*3.86+(motion.matches?0:performance.now()/152)))
    bar.style.height=(8+Math.round(a*39*Math.sqrt(Math.min(1,level||0))))+'px'
  }
  if(!v.demo)source(thinking?'本机正在准备回应':'声音只在本机识别 · 不保存',!thinking)
}

async function listen(v,item){
  enter('listen',1)
  $('listening').classList.add('idle')
  $('listenTitle').textContent=v.demo?'轮到你说啦':'麦克风准备中'
  $('choices').hidden=!v.demo||auto
  $('listenHint').textContent=v.demo?(auto?'正在模拟游客回答':'按左右键选择 · 空格跳过'):
    v.arrival.from?'说“跳过”就继续':(v.party>1?'请轮流说 · ':'')+'可以说“跳过”或“不拍照”'
  for(const [i,b] of [...$('choices').children].entries())b.textContent=(i?'→　':'←　')+item.choices[i]
  $('timeLeft').style.width='100%'
  if(!v.demo)source('声音只在本机识别 · 不保存')
  let result
  if(v.demo){
    const duration=auto?5100:18000
    result=await step(v,duration,{skip:2,tick:elapsed=>{
      const count=auto?Math.max(0,Math.floor((elapsed-560)*item.demo.length/3050)):0
      listenFeedback(v,{marker:auto&&count?'speaking':'ready',heard:item.demo.slice(0,count),
        level:auto?.52+.42*Math.sin(elapsed/235):0,elapsed:22000*elapsed/duration})
    }})
  }else{
    result=await step(v,62500,{op:'talk',extra:{round:v.round},skip:2,feedback:p=>listenFeedback(v,p)})
  }
  check(v)
  if(result.event==='declined'){
    v.declined=true
    if(result.noCamera){
      v.noCamera=true;v.camera?.close();v.camera=null
    }
    $('listening').hidden=true
    $('words').textContent=''
    source('已停止本轮倾听')
    await say(v,'declined',1,v.noCamera?'镜头关好啦，咱们接着聊。':'好呀，这次就不拍照了。')
  }
  if(result.event!=='answered'){
    const choice=Number.isInteger(result.event)?result.event:v.demo&&auto&&result.event==='timeout'?undefined:2
    result=await request(v,'talk',{round:v.round,choice})
  }
  source(v.demo?label():label()+' · 本机对白')
  return result
}

async function question(v){
  const item=v.person.rounds[v.round]
  await say(v,'ask',1,item.ask)
  const result=await listen(v,item)
  check(v)
  if(result.reply?.text){
    $('said').textContent=result.heard.join(' · ').slice(0,30)
    const verdict={near:'差一\n点点',right:'答对\n啦！',low:'再高\n一点',high:'再低\n一点',close:'很接\n近！'}[result.verdict]
    $('verdict').hidden=!verdict
    $('verdict').textContent=verdict||''
    await say(v,'answer',1,result.reply.text)
  }
  result.heard=[]
  play('page')
  knowledge(result.card,v.person)
  const facts=result.facts.length?result.facts:[{text:v.person.cards[result.card].title}]
  for(const fact of facts){
    check(v)
    // The seal's first fact is about wishes. Its wildlife card belongs to the next line.
    const show=result.card!=='taoist-1'||fact.id!=='r1.fact'
    enter('fact',1)
    $('card').hidden=!show
    writeLine(v,fact.text)
    const action=await wait(v,dwell(fact.text),true)
    if(action.event==='collect')break
  }
  check(v)
  if(result.card==='wind-3h'||result.card==='wind-3'){
    group.cards=group.cards.filter(id=>id!=='wind-3h'&&id!=='wind-3')
  }
  if(!group.cards.includes(result.card))group.cards.push(result.card)
  if(!motion.matches){
    const card=$('card'),slot=document.querySelector('.slot.now')
    const a=card.getBoundingClientRect(),b=slot.getBoundingClientRect()
    const zoom=$('stage').getBoundingClientRect().width/1920
    const dx=(b.x-a.x+(b.width-a.width)/2)/zoom,dy=(b.y-a.y+(b.height-a.height)/2)/zoom
    const flight=card.animate([{transform:'none'},{transform:'translate('+dx+'px,'+dy+'px) rotate(7deg) scale(.056)',opacity:.45}],
      {duration:645/speed,easing:'cubic-bezier(.6,.01,.35,.98)',fill:'forwards'})
    try{await wait(v,650)}finally{flight.cancel()}
    check(v)
    slot.classList.remove('collect');void slot.offsetWidth;slot.classList.add('collect')
  }
  play('choice')
  $('card').hidden=true
}

function gestureFeedback(v,{marker,checks}){
  if(!marker)return
  const percent=checks?.[0]||0
  $('progressRing').setAttribute('stroke-dashoffset',100-percent)
  $('gestureHint').textContent=percent>=100?'收到啦！':percent?'看见你的手啦 · 再保持 '+Math.ceil((100-percent)*.03)+' 秒':
    ({present:'看见手啦，试试上面的动作',hold:'保持住，数完就好',closer:'手掌朝镜头推近一点',reverse:'向左再向右挥回来'})[marker]||'请一位朋友举手，让整只手入镜'
  if(!v.demo)source(label()+' · 识别手势',true)
}
async function gesture(v){
  const p=v.person
  if(v.noCamera)return
  await say(v,'story',2,p.lines['action.story'])
  $('gesture').innerHTML=target(p.key)
  $('prompt').textContent=p.prompt
  $('gestureHint').textContent=v.demo?'正在模拟游客动作':'镜头准备中'
  if(!v.demo)source(label()+' · 准备识别手势')
  enter('action',2)
  writeLine(v,p.lines.action)
  const started=performance.now()
  const result=await step(v,v.demo?5200:36500,{op:v.demo?null:'gesture',skip:'skip',
    feedback:packet=>gestureFeedback(v,packet),
    tick:v.demo?elapsed=>gestureFeedback(v,{marker:'present',checks:[Math.round(Math.min(100,Math.max(0,elapsed-1240)/32))]}):null})
  check(v)
  const done=v.demo&&result.event!=='skip'?await request(v,'gesture'):result
  check(v)
  if(done.event==='done')gestureFeedback(v,{marker:'hold',checks:[100]})
  const remaining=dwell(p.lines.action)-(performance.now()-started)*speed
  if(remaining>0&&done.event!=='skip')await wait(v,remaining,true)
  source(v.demo?label():'识别结束 · 不保存画面')
  if(done.event==='done'){
    play('reward')
    await say(v,'reward',2)
    await say(v,'encore',2)
  }else await say(v,'miss',2,p.lines['action.miss'])
}

function gauges(values=[]){
  const holder=$('checks')
  if(holder.childElementCount!==values.length){
    holder.replaceChildren()
    for(const value of values){
      const mark=document.createElement('div')
      mark.append(document.createElement('b'),document.createElement('span'))
      holder.append(mark)
    }
  }
  for(const [i,p] of values.entries()){
    const mark=holder.children[i]
    const side=values.length===1?'':values.length===2?['左边','右边'][i]:['左边','中间','右边'][i]
    mark.classList.toggle('confirmed',p===100)
    mark.children[0].style.setProperty('--done',p+'%')
    mark.children[0].textContent=p===100?'✓':String(Math.ceil((100-p)*.03))
    mark.children[1].textContent=side||(p===100?'已确认':p?'保持住':'比 V')
  }
}

function pauseMirror(v,connection){
  if(!v.poseStart)return
  v.studio.reset()
  v.poseStart=0;v.lastFrame=0;v.lastNumber=null
  $('countdown').textContent=''
  $('hint').textContent=connection?'画面已暂停，恢复后重新倒数':'站位变了，请重新确认'
  enter('offer',3)
  source(label()+' · 倒计时已暂停',true)
}
function photoTick(v,now){
  if(!v.poseStart){
    v.poseStart=now;v.lastNumber=null
    enter('pose',3)
    source(v.demo?'彩排示意 · 无采集':'镜像预览 · 仅在本机显示',!v.demo)
    $('studioCaption').textContent='全员已确认 · 可以放下手，摆个喜欢的姿势'
  }
  const arrange=v.demo?2400:6200, seconds=v.demo?3:5
  const left=arrange+seconds*1000-(now-v.poseStart)*speed
  if(left>seconds*1000)return
  if(left<=0){
    // Only a freshly decoded, consented frame may complete this step.
    v.send?.('taken')
    return
  }
  if(phase!=='countdown'){
    enter('countdown',3)
    $('studioCaption').textContent='看镜头，保持姿势'
  }
  const n=Math.ceil(left/1000)
  if(n!==v.lastNumber){
    $('countdown').textContent=String(n)
    play('countdown')
    v.lastNumber=n
  }
}
async function booth(v,packet,active){
  const {marker,checks,jpeg}=packet
  if(!marker)return
  if(marker!=='live'||!checks?.length||checks.some(x=>x!==100)){
    pauseMirror(v,marker==='paused');gauges(checks)
    $('hint').textContent=({center:'请站在镜头中央，靠近一点',crowd:'最多三位，请旁观的朋友移到画面外',
      paused:'画面已暂停，请稍候',consenting:'每个人在脸旁比 V 三秒'})[marker]||'愿意合影的每一位，在脸旁比 V'
    return
  }
  if(!jpeg)return
  const start=performance.now()
  const painted=await v.studio.live(jpeg,()=>active()&&performance.now()-start<650)
  if(!active())return
  if(!painted)return pauseMirror(v,true)
  const now=performance.now()
  if(v.lastFrame&&now-v.lastFrame>780)v.poseStart=0
  v.lastFrame=now
  clearTimeout(v.frameExpiry)
  v.frameExpiry=setTimeout(()=>pauseMirror(v,true),780)
  photoTick(v,now)
}

async function photo(v){
  if(v.declined||v.photoStarted)return
  v.photoStarted=true
  try{
    const view=await studio(v.person,$('viewfinder'),actors,v.demo)
    check(v);v.studio=view
    if(v.camera){
      $('studioCaption').textContent='正在等待画面'
      source('本机镜像预览 · 未拍照',true)
    }
    await say(v,'invite',3,v.arrival.from?'一起合个影吧？':v.person.lines.invite)
    const art=v.demo?await picture('/scenes/rehearsal.png'):null
    check(v)
    enter('offer',3)
    $('hint').textContent=v.demo?'模拟三人比 V 确认':'请站在镜头中央，旁观者请留在画面外'
    source(v.demo?label():'正在等待每个人同意',!v.demo)
    let result
    if(v.demo){
      const confirm=await step(v,3700,{skip:'skip',tick:ms=>gauges([0,1,2].map(i=>Math.max(0,Math.min(100,Math.round((ms-i*220)/30)))))})
      check(v)
      if(confirm.event==='skip')return
      view.paint(art)
      photoTick(v,performance.now())
      result=await step(v,7500,{skip:'skip',tick:()=>photoTick(v,performance.now())})
    }else{
      result=await step(v,72500,{op:'booth',skip:'skip',feedback:(p,active)=>booth(v,p,active)})
    }
    check(v)
    if(result.event!=='taken'||!v.poseStart)return
    v.camera?.close();v.camera=null
    play('shutter')
    enter('postcard',3)
    source(v.demo?'彩排示意 · 无采集':'合影仅本次可见')
    $('studioCaption').textContent=v.demo?'相遇在青岛':'可用手机拍下合影 · 16 秒后清除画面'
    await wait(v,v.demo?4600:16000,true)
  }catch(e){
    check(v)
    toast('合影没有拍成，回礼照常送出')
  }finally{
    if(visit===v){
      clearTimeout(v.frameExpiry)
      v.studio?.dispose();v.studio=null
      $('photoSave').onclick=null
      $('countdown').textContent=''
      $('mirror').hidden=true
      body.removeAttribute('data-arranging')
      source(label())
    }
  }
}


async function finish(v){
  v.camera?.close();v.camera=null
  const result=await request(v,'stamp')
  check(v)
  group.met=result.session.met
  group.cards=result.session.cards
  group.stamps[v.person.key]=result.stamp
  group.next=result.next
  v.sealed=true
  enter('stamp',4)
  album(station,group)
  travelPage(v.person,group)
  source('电子手账 · 不含照片')
  play('page')
  const first=await wait(v,motion.matches?50:1110,true)
  if(first.event!=='skip'){
    play('stamp')
    await wait(v,22500,true)
  }
  if(result.finale){
    source(label())
    await say(v,'last',4,v.person.lines.finale)
    await ending(v)
    return
  }
  source(label())
  await say(v,'refer',4,v.person.lines['refer.'+result.next])
  await say(v,'goodbye',4)
  facade(station,group)
  enter('return')
  await wait(v,motion.matches?160:1860)
  check(v)
  cycle()
}
async function ending(v){
  $('land').src=worldPath('desk')
  enter('finale')
  album(station,group)
  finale(station,group,speed)
  let stamps=0
  source('已集齐 · 本组足迹 1 分钟后清空')
  await step(v,60000,{skip:'skip',tick:ms=>{
    if(stamps<4&&ms>1130+stamps*860){play('stamp');stamps++}
  }})
  check(v)
  reset()
}

async function cycle(instant=false,resume=null){
  stop()
  if(document.hidden||document.querySelector('dialog[open]'))return
  const v=visit={id:crypto.randomUUID(),session:group.id,demo:station.mode==='demo',round:0,...resume,controller:new AbortController()}
  try{
    if(group.met.length===station.ring.length)return await ending(v)
    if(!v.arrival)v.arrival=await door(v,instant)
    else await setupCamera(v)
    check(v)
    await welcome(v)
    while(v.round<3){
      await question(v)
      v.round++
    }
    if(!v.photoStarted)await gesture(v)
    await photo(v)
    check(v)
    await finish(v)
  }catch(e){
    if(visit!==v||e===cancelled)return
    console.warn('展台自动恢复',e?.name)
    stop();enter('paused');source('正在重新连接本机服务')
    await new Promise(resolve=>setTimeout(resolve,2200))
    if(!visit&&v.session===group.id)reset()
  }
}

function suspend(){
  const v=visit
  if(!v)return
  // Resume the same stop, excluding transcripts, pixels and partial consent.
  if(v.arrival&&!v.sealed){
    const {id,arrival,round,declined,noCamera,photoStarted,introduced,party}=v
    paused={id,arrival,round,declined,noCamera,photoStarted,introduced,party}
  }
  stop()
  enter('paused');source('展台暂停 · 未采集')
}
function resume(){
  if(document.hidden||document.querySelector('dialog[open]')||visit||!station)return
  if(group.expires&&Date.now()>=group.expires){reset();return}
  const state=paused
  paused=null
  cycle(false,state)
}
function modal(id){
  if(!station||document.querySelector('dialog[open]'))return
  suspend()
  if(id==='book')collection(station,group)
  else $('device').textContent=station.mode==='demo'?'本机彩排，不启用麦克风和镜头。':label()+'互动，镜像仅在本机预览，合影须全员同意。'
  $(id).showModal()
  $(id).onclose=()=>{
    $('collection').replaceChildren()
    resume()
  }
}
$('stageTouch').onclick=knock
$('album').onclick=()=>modal('book')
$('volume').onclick=toggleSound
$('notebook').onclick=event=>{
  if(!event.target.closest('.qrrow button'))return
  const open=$('notebook').classList.toggle('zoomCode')
  event.target.closest('button').setAttribute('aria-expanded',String(open))
}
$('action').onclick=()=>visit?.send?.('skip')
$('card').onclick=e=>{if(e.target.closest('#collect'))visit?.send?.('collect')}
for(const [i,button] of [...$('choices').children].entries())button.onclick=()=>visit?.send?.(i)
addEventListener('pagehide',()=>{if(station)reset(false)})
addEventListener('pageshow',event=>{if(event.persisted)location.reload()})
document.addEventListener('visibilitychange',()=>document.hidden?suspend():resume())
addEventListener('keydown',event=>{
  if(!station||event.repeat||event.ctrlKey||event.altKey||event.metaKey)return
  const key=event.key.toLowerCase()
  const dialog=document.querySelector('dialog[open]')
  if(key==='escape'){
    event.preventDefault()
    // With a dialog open, Esc only closes it; the visitors' journey is kept.
    if(dialog)dialog.close()
    else reset()
    return
  }
  if(dialog||document.hidden)return
  if(key==='f1'){event.preventDefault();modal('help')}
  else if(key==='m')toggleSound()
  else if(key==='b')modal('book')
  else if(key===' '||key==='enter'){
    if(key==='enter'&&document.activeElement.matches('button'))return
    event.preventDefault()
    if(phase==='door')knock()
    else visit?.send?.()
  }else if(phase==='listen'&&['arrowleft','arrowright'].includes(key)){
    event.preventDefault();visit?.send?.(key==='arrowleft'?0:1)
  }else if(station.mode==='demo'&&/^[1-4]$/.test(key)){
    const requested=station.ring[Number(key)-1]
    if(phase!=='door'||group.met.includes(requested))reset(false)
    nextKey=requested;auto=true
    cycle(true)
  }else if(station.mode==='demo'&&key==='d'){
    auto=!auto
    if(phase==='door')cycle()
    toast(auto?'已切换到自动彩排':'已切换到手动体验')
  }
})

async function stationInfo(){
  const response=await fetch('/api/status',{cache:'no-store',signal:AbortSignal.timeout(4500)})
  const data=await response.json()
  if(data.app!=='knock-qingdao-v7')throw Error('Unexpected station version')
  return data
}
async function boot(){
  try{station=await stationInfo()}
  catch{
    source('正在连接本机展台…')
    setTimeout(boot,2450)
    return
  }
  $('mic').innerHTML=icon.mic
  $('handIcon').innerHTML=handDots()
  $('wave').innerHTML='<i></i>'.repeat(19)
  if(station.mode==='demo'){
    auto=params.get('mode')!=='manual'
    if(station.ring.includes(params.get('ip')))nextKey=params.get('ip')
    speed=Math.max(.5,Math.min(40,Number(params.get('speed'))||1))
  }
  $('stage').style.setProperty('--beat',1/speed+'s')
  try{initSound()}catch{$('volume').hidden=true}
  $('opened').onload=()=>$('opened').hidden=false
  $('opened').src=worldPath('facade-open')
  group=fresh()
  cycle()
  actors=await visual
  if(actors&&visit?.person)actors.show(visit.person.key,speed)
  for(const key of station.ring){
    picture(worldPath(key)).catch(()=>{})
    picture(portraitPath(key)).catch(()=>{})
  }
  if(actors&&nextKey)actors.warm(nextKey).catch(()=>{})
}
boot()
