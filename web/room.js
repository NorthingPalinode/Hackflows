import { ambience } from './effects.js'
import { picture, ticketImage, saveCanvas, collection, collect, drawCode } from './ticket.js'
import { camera } from './camera.js'
import { studio } from './studio.js'
import { setCast, initSound, toggleSound, prime, say, sound, stopVoice } from './sound.js'

const $ = id => document.getElementById(id)
const body = document.body
const params = new URLSearchParams(location.search)
const effects = ambience($('fx'))
const motion = matchMedia('(prefers-reduced-motion: reduce)')
const visual = import('./actor.js').then(lib=>lib.stage($('model'),$('actor'))).catch(()=>null)
const cancelled = Symbol('visit ended')
let actors, status, people=[], visit, timer, modalToken=0, nextKey=null, auto=false, deck=[], round=0, speed=1
let phase='boot', progress, lastKnock=0
const announcements = {
  demo:'自动彩排 · 无采集', touch:'手动体验 · 无采集', desktop:'本机互动', board:'松果 CAM'
}

function toast(message,ms=2300){
  clearTimeout(timer);$('notice').textContent=message;$('notice').hidden=false
  timer=setTimeout(()=>$('notice').hidden=true,ms)
}
function source(text,live=false){
  $('source').textContent=text;body.dataset.live=String(live)
}
function timing(ms){
  progress?.cancel()
  $('progress').hidden=!ms||motion.matches
  if(ms&&!motion.matches)progress=$('progress').animate([{transform:'scaleX(1)'},{transform:'scaleX(0)'}],
    {duration:ms/speed,fill:'forwards',easing:'linear'})
}
function enter(name,caption='',hint=''){
  phase=name
  body.dataset.phase=name
  $('caption').textContent=caption
  $('hint').textContent=hint
  $('knocks').hidden=name!=='door'
  $('heading').hidden=!['intro','listen','choice','answer','action','reward','encore','offer','invite','goodbye'].includes(name)
  $('levels').hidden=name!=='listen'
  const full=['pose','countdown','postcard'].includes(name)||(['offer','invite'].includes(name)&&!!(visit?.camera||visit?.rehearsal))
  $('mirror').hidden=!full
  $('mini').hidden=!visit?.camera||full
  if(full){
    $('heading').hidden=true
    visit.camera?.show()
  }
  body.toggleAttribute('data-studio',full)
  $('checks').hidden=true
  $('checks').replaceChildren()
  body.removeAttribute('data-hearing')
  $('choices').hidden=name!=='choice'
  $('action').hidden=name!=='action'
  $('stageTouch').disabled=!['door','action'].includes(name)
  $('stageTouch').setAttribute('aria-label',name==='action'?visit.person.prompt:'轻敲门环')
  $('keepsake').hidden=name!=='ticket'
  $('delivery').hidden=name!=='gift'
  $('countdown').hidden=name!=='countdown'
  $('album').hidden=name!=='door'||!Object.keys(collection()).length
  $('door').hidden=!['boot','door','opening','return'].includes(name)
  $('door').classList.toggle('closing',name==='return')
  $('door').classList.toggle('open',name==='opening')
  $('message').hidden=['opening','gift','return'].includes(name)
  effects(name,visit?.person)
  actors?.cue(name)
  timing()
}
function stillHere(v) {
  if(!v||visit!==v||v.controller.signal.aborted)throw cancelled
}
function abortable(v, setup) {
  stillHere(v)
  return new Promise((resolve,reject)=>{
    const signal=v.controller.signal
    const abort=()=>{cleanup();reject(cancelled)}
    const done=value=>{signal.removeEventListener('abort',abort);cleanup();resolve(value)}
    const cleanup=setup(done)
    signal.addEventListener('abort',abort,{once:true})
  })
}
function wait(v,ms) {
  return abortable(v,done=>{
    const handle=setTimeout(done,ms/speed)
    return ()=>clearTimeout(handle)
  })
}
function cancelSignal(v){
  if(!v?.pending)return
  return fetch('/api/action',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json'},
    body:JSON.stringify({id:v.id,action:'cancel'})}).catch(()=>{})
}

async function request(v,action,extra={},timeout=4500) {
  stillHere(v)
  const until=performance.now()+timeout
  for (;;) {
    const response=await fetch('/api/action',{
      method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({id:v.id,action,...extra}),
      signal:AbortSignal.any([v.controller.signal,AbortSignal.timeout(timeout)])
    })
    stillHere(v)
    if(response.status===409&&performance.now()<until){await wait(v,100);continue}
    if(!response.ok)throw new Error(action+' / '+response.status)
    return response.json()
  }
}

function gauges(values,booth=false){
  const holder=$('checks')
  holder.hidden=!values?.length
  if(holder.hidden)return
  if(holder.childElementCount!==values.length){
    holder.replaceChildren()
    for(let i=0;i<values.length;i++){
      const mark=document.createElement('div')
      mark.append(document.createElement('b'),document.createElement('span'))
      holder.append(mark)
    }
  }
  for(const [i,p] of values.entries()){
    const mark=holder.children[i]
    const label=values.length===1?'':values.length===2?['左边','右边'][i]:['左边','中间','右边'][i]
    mark.classList.toggle('confirmed',p===100)
    mark.children[0].style.setProperty('--done',p+'%')
    mark.children[0].textContent=p===100?'✓':p?String(Math.ceil((100-p)*.03)):'3'
    mark.children[1].textContent=label||(p===100?'已确认':p?'保持住':booth?'比 V':'秒')
  }
}

function monitor(v,op,token){
  let previous='',clockStarted=false,serial=0
  const here=()=>v===visit&&v.pending===token
  const waiting=op==='listen'
  const label=announcements[status.mode]
  if(waiting){
    source(label+' · 正在准备麦克风')
    $('caption').textContent='门灯正在亮起，请稍候'
  }else if(op==='talk'){
    $('caption').textContent='等麦克风亮起，就能和我说话'
    $('hint').textContent='声音仅在本机处理，不保存录音'
  }else{
    $('hint').textContent=op==='booth'?'请站在镜头中央，旁观者请留在画面外':'镜头正在准备，稍后再做动作'
  }
  function pauseMirror(connection=false){
    if(!here()||!v.poseStart)return
    v.studio.reset()
    v.poseStart=0
    v.lastFrame=0
    v.lastNumber=null
    $('countdown').textContent=''
    enter('offer',connection?'画面已暂停':'站位变了，请重新确认',connection?'保持站位，等画面恢复再倒数':'')
    source(label+' · 倒计时已暂停',true)
  }
  async function read(){
    if(!here())return
    try{
      const response=await fetch('/api/feedback/'+v.id+'?n='+serial,{signal:AbortSignal.any([v.controller.signal,AbortSignal.timeout(1800)])})
      const packet=await response.json(),marker=packet.marker
      if(!here())return
      if(marker&&!clockStarted){
        clockStarted=true
        if(waiting){
          source(label+' · 正在听敲门声',true)
          if(!lastKnock)$('caption').textContent=v.welcome
        }else if(op==='talk'){
          source(label+' · 正在听你说话',true)
          timing(Math.max(1000,22000-packet.elapsed))
        }else if(op==='gesture'){
          source(label+' · 识别动作，不拍照',true)
          v.promptWhenReady?.()
          timing(Math.max(1000,20000-packet.elapsed))
        }else if(op==='booth'){
          source(label+' · 等待每个人同意',true)
          timing(Math.max(1000,26000-packet.elapsed))
        }
      }
      if(waiting&&marker!==previous&&!lastKnock){
        if(marker==='first'){
          cueHit(1,true)
          $('caption').textContent='听到一次，再敲一下'
        }else if(previous==='first'){
          $('caption').textContent=v.welcome
          for(const dot of $('knocks').children)dot.classList.remove('active')
        }
      }else if(op==='talk'&&marker&&marker!==previous){
        body.dataset.hearing=marker
        const speaking=marker==='speaking',next=marker==='next',thinking=marker==='thinking'||marker==='voicing'
        const another=v.party>1&&(packet.parts||0)<v.party
        if(thinking){
          $('caption').textContent=marker==='voicing'?({
            brewer:'让我把这句话，装进杯里…',gull:'嘿，阿白有主意啦！',
            taoist:'唔，贫道想到了。',wind:'这就捎句话给你…'
          })[v.person.key]:'听到啦，让我想一想…'
          $('hint').textContent=''
          source(label+' · 正在准备回应')
          timing()
        }else{
          $('caption').textContent=speaking?'我在听，慢慢说':next?(another?'下一位想说什么？':'听到啦'):'现在可以说话啦'
          if(speaking||next)timing()
          $('hint').textContent=next?(another?'同伴可以接着说，没人说就继续':'还可以继续说'):v.party>1?'请轮流说 · 可说“跳过”或“不拍照”':'可说“跳过”或“不拍照”'
          if(!speaking&&!next&&v.question)$('caption').textContent=v.question.split(/[！。]/).filter(Boolean).at(-1)
        }
      }else if(op==='gesture'&&marker){
        gauges(packet.checks)
        $('hint').textContent=({present:'看见手了，试试上面的动作',hold:'保持住，数完就好',
          closer:'手掌朝镜头推近一点',reverse:'向左再向右挥回来'})[marker]||'请一位朋友举手，让整只手入镜'
      }else if(op==='booth'){
        if(marker==='live'&&packet.jpeg){
          serial=packet.serial
          const received=performance.now()
          const painted=await v.studio.live(packet.jpeg,()=>here()&&performance.now()-received<650)
          if(!here())return
          if(!painted)pauseMirror(true)
          else{
            const now=performance.now()
            if(v.lastFrame&&now-v.lastFrame>780)v.poseStart=0
            v.lastFrame=now
            clearTimeout(v.frameExpiry)
            v.frameExpiry=setTimeout(()=>pauseMirror(true),780)
            photoTick(v,now)
          }
        }else if(marker&&marker!=='live'){
          pauseMirror(marker==='paused')
          gauges(packet.checks,true)
          $('hint').textContent=({center:'请站在镜头中央，靠近一点',crowd:'镜头前最多三位，请旁观的朋友移到画面外',
            paused:'画面已暂停，请稍候',consenting:'每人脸旁比 V 三秒，全员确认后开始倒数'})[marker]||
            '愿意合影的每个人，在脸旁比 V 三秒 · 不做就跳过'
        }
      }
      previous=marker
    }catch{
      if(op==='booth')pauseMirror(true)
    }
    if(here())setTimeout(read,op==='booth'?(v.poseStart?39:72):waiting?97:121)
  }
  setTimeout(read,90)
}

// Exactly one winner per step: device event, local accessibility shortcut, or timeout.
// A manual override cancels the remote worker before the next sensor can take the device.
function input(v,ms,op,defaultEvent='timeout') {
  return abortable(v,done=>{
    let ended=false, handle
    const finish=result=>{if(!ended)done(result)}
    v.send=event=>finish({event})
    if(ms)handle=setTimeout(()=>finish({event:defaultEvent}),ms/speed)
    if(op){
      const token=Symbol(op)
      v.pending=token
      monitor(v,op,token)
      request(v,op,{},({listen:status.mode==='board'?105000:24000,talk:62000,gesture:36000,booth:72000})[op]||12000)
        .then(result=>{
          if(v.pending===token)v.pending=null
          finish(result)
        }).catch(()=>finish({event:'unavailable'}))
    }
    return ()=>{
      ended=true;clearTimeout(handle);clearTimeout(v.frameExpiry);v.send=null
      cancelSignal(v)
      v.pending=null
    }
  })
}
function endVisit(){
  if(visit){
    visit.camera?.close()
    visit.studio?.dispose()
    body.removeAttribute('data-studio')
    if(visit.pending&&!visit.send)cancelSignal(visit)
    clearTimeout(visit.single)
    visit.controller.abort()
    visit=null
  }
  timing();stopVoice();actors?.hide()
  $('viewfinder').width=1;$('viewfinder').height=1
  $('print').width=1;$('print').height=1
  $('qr').width=1;$('qr').height=1
  $('notice').hidden=true
  $('countdown').textContent=''
  $('save').onclick=null
  $('photoSave').onclick=null
  body.removeAttribute('data-key')
  $('portrait').removeAttribute('src')
  $('land').removeAttribute('src')
  lastKnock=0
}
function cueHit(n,quiet=false) {
  if(!quiet && speed===1)sound('knock')
  const door=$('door')
  door.classList.remove('struck')
  void door.offsetWidth
  door.classList.add('struck')
  for(const [i,dot] of [...$('knocks').children].entries())dot.classList.toggle('active',i<n)
}
function knock(){
  if(!visit || phase!=='door' || !visit.send)return
  const now=performance.now()
  if(!lastKnock || now-lastKnock>1900){
    lastKnock=now
    cueHit(1); $('caption').textContent='已敲一次，再敲一下'
    const v=visit
    clearTimeout(v.single)
    v.single=setTimeout(()=>{
      if(v!==visit||phase!=='door')return
      lastKnock=0
      for(const dot of $('knocks').children)dot.classList.remove('active')
      $('caption').textContent=v.welcome
    },1900)
  }else{
    cueHit(2);clearTimeout(visit.single)
    visit.send?.('tap')
  }
}
function drawKey(){
  if(nextKey){
    const key=nextKey;nextKey=null
    deck=deck.filter(k=>k!==key)
    return key
  }
  if(!deck.length)deck=['taoist','gull','brewer','wind']
  return deck.shift()
}

async function atDoor(v) {
  $('door').classList.remove('struck')
  for(const dot of $('knocks').children)dot.classList.remove('active')
  $('door').classList.toggle('arrive',round>0)
  $('actor').hidden=true
  const demo=status.mode==='demo'
  let fallback=false
  if(!demo && !status.online){
    if(status.canConnect) await request(v,'connect',{},11500).catch(()=>{})
    status=await stationInfo()
    stillHere(v)
    fallback=!status.online
  }
  if(!demo&&!fallback&&status.preview){
    const accepted=await request(v,'view')
    stillHere(v)
    if(accepted.event==='view')v.camera=camera(v,()=>phase)
    else fallback=true
  }
  for (;;) {
    const automatic=(demo&&auto)||fallback
    const listen=!demo&&!fallback
    source(fallback?'设备暂不可用 · 自动彩排':listen?announcements[status.mode]+' · 正在听敲门声':auto?announcements.demo:announcements.touch,listen)
    v.welcome=listen?'一至三人站到镜头前，轻敲桌面两下':automatic?'看一场青岛奇遇，收一张纪念票':'轻触门环两次，或按两次空格'
    enter('door',v.welcome)
    const deadline=status.mode==='board'?105500:24500
    const result=await input(v,listen?deadline:automatic?(v.instant?420:4400):0,listen?'listen':null)
    stillHere(v)
    if(result.event==='open'){
      cueHit(2,true);return result
    }
    if(result.event==='tap'){
      const key=nextKey; nextKey=null
      return request(v,'tap',key?{resident:key}:{})
    }
    if(listen){
      if(result.event==='timeout'||result.event==='cancelled')continue
      fallback=true
      v.camera?.close();v.camera=null
      if(status.mode==='board')status.online=false
      continue
    }
    if(!automatic)continue
    if(lastKnock){ await wait(v,200);continue }
    cueHit(1)
    $('caption').textContent='已敲一次，再敲一下'
    await wait(v,480)
    cueHit(2)
    v.rehearsal=true
    source(announcements.demo)
    return request(v,'demo',demo?{resident:drawKey()}:{})
  }
}

async function line(v,name,field,text,minMs=1550) {
  stillHere(v)
  enter(name,text,name==='invite'&&!v.rehearsal?'稍后出现确认圈时再比 V，邀请期间不拍照':'')
  const duration=await say(v.person.key,field,text,speed===1)
  await wait(v,Math.max(duration,minMs))
}

async function welcome(v,arrival){
  v.person=people.find(p=>p.key===arrival.resident)
  const r=v.person
  body.dataset.key=r.key
  $('land').src='/scenes/'+r.key+'.webp'
  $('world').dataset.room=r.key
  $('portrait').src='/portraits/'+r.key+'.png'
  $('who').textContent=r.name
  $('place').textContent=r.place
  $('actor').hidden=false
  $('actor').dataset.render='portrait'
  prime(r.key)
  const images=Promise.allSettled([$('land').decode(),$('portrait').decode()])
  actors?.show(r.key)
  if(!v.rehearsal)source(status.mode==='demo'?announcements.touch:announcements[status.mode]+' · 正在确认人数')
  await Promise.race([images,wait(v,1000)])
  stillHere(v)
  if(speed===1)sound('open',r.key)
  enter('opening')
  const arrivalTime=wait(v,motion.matches?360:2260).catch(()=>{})
  const real=status.mode!=='demo'&&!v.rehearsal
  let greeting
  if(real){
    v.pending=Symbol('party')
    source(announcements[status.mode]+' · 人数检测，不拍照',true)
    try{
      const found=await request(v,'party',{},9600)
      v.party=found.count||0
      if(found.field&&found.line)greeting=found
    }catch{cancelSignal(v);v.party=0}
    finally{v.pending=null}
    stillHere(v)
    source(announcements[status.mode]+' · '+(v.party?v.party+' 人同行':'青岛奇遇'))
  }else v.party=v.rehearsal?3:1
  await arrivalTime
  stillHere(v)
  const field=({2:'pair',3:'trio'})[v.party]||'hello'
  v.question=greeting?.line||r[field]
  await line(v,'intro',greeting?.field||field,v.question)
}

async function question(v){
  const person=v.person
  const real=!v.rehearsal&&status.mode!=='demo'
  let result
  if(real){
    source(announcements[status.mode]+' · 正在准备麦克风')
    enter('listen')
    result=await input(v,63500,'talk')
    stillHere(v)
    timing()
    source(announcements[status.mode]+' · 本机对白')
    if(result.event==='declined'){
      v.declined=true;v.noCamera=!!result.noCamera
      if(v.noCamera){v.camera?.close();v.camera=null}
      enter('recovery',v.noCamera?'镜头已停用，直接收礼吧':'好，咱们跳过合影')
      await wait(v,1750)
      return
    }
    if(result.event==='answered'){
      source(announcements[status.mode]+(status.speech?.clips?.includes(person.key+'-'+result.field)?' · 正在回应':' · 字幕回应'))
      enter('answer',result.line)
      const length=await say(person.key,result.field,result.line,speed===1)
      await wait(v,Math.max(length,1900))
      return
    }
  }else if(v.rehearsal){
    enter('listen','“'+person.example.replace('。','')+'”','正在模拟游客回答')
    body.dataset.hearing='speaking'
    timing(3350)
    result=await input(v,3350,null,'example')
  }else{
    for(const [i,id] of ['first','second'].entries()){
      $(id).textContent=person.routes[i].label
      $(id).classList.remove('chosen')
    }
    enter('choice','你会怎么选？','按左右方向键选择，也可以等候继续')
    timing(17500)
    result=await input(v,17500,null)
  }
  stillHere(v)
  const pick=({first:0,second:1,example:person.key==='taoist'?0:1})[result.event]??2
  const saved=await request(v,'choose',{index:pick})
  stillHere(v)
  timing()
  if(saved.index===2){
    if(result.event==='unavailable'){
      source('暂时没听清 · 继续体验')
      await wait(v,950)
    }
    return
  }
  if(speed===1)sound('choice')
  const field=person.key==='taoist'&&result.event==='example'?'talk_exam':'reply'+saved.index
  const text=field==='talk_exam'?person.demoReply:person.routes[saved.index].reply
  await line(v,'answer',field,text)
}

async function gift(v) {
  const r=v.person,live=!v.rehearsal&&status.mode!=='demo'&&!v.noCamera
  $('motion').src=r.gesture==='fist'?'/icons/hand-fist.svg':'/icons/hand.svg'
  $('prompt').textContent=r.prompt
  enter('action','',v.rehearsal?'正在模拟游客动作':live?'请让整只手入镜':'按空格回应，也可等候继续')
  if(live)source(announcements[status.mode]+' · 准备识别动作')
  let voice=Promise.resolve(0),started=0
  v.promptWhenReady=()=>{
    if(started || v!==visit)return
    started=performance.now()
    voice=say(r.key,'action',r.action,speed===1)
  }
  if(!live&&!v.noCamera)v.promptWhenReady()
  if(v.noCamera)$('action').hidden=true
  const limit=v.rehearsal?5000:live?36500:20000
  if(!live)timing(limit)
  const result=v.noCamera?{event:'timeout'}:await input(v,limit,live?'gesture':null)
  stillHere(v)
  v.promptWhenReady=null
  const done=result.event==='ticket'
  const action=result.event==='touch'?'touch':v.rehearsal?'simulate':'skip'
  const pack=done?result:await request(v,action)
  stillHere(v)
  if(!pack.ticket)throw new Error('Missing ticket')
  v.ticket=pack.ticket
  v.image=ticketImage(v.ticket,r).catch(()=>null)
  collect(r.key,v.ticket)
  timing()
  $('checks').hidden=true
  if(live)source(announcements[status.mode]+' · 电子回礼')
  $('hint').textContent=result.event==='unavailable'?'镜头暂不可用，回礼照常送出':
    v.ticket.response==='skip'?'这次我来演给你看':v.rehearsal?'动作示范完成':done?'看见你的动作啦！':'收到啦！'
  const remain=(await voice)-(performance.now()-started)*speed
  await wait(v,Math.max(610,remain+130))
  if(speed===1)sound('reward',r.key)
  await line(v,'reward','reward',r.reward,r.key==='taoist'?2900:2570)
  await line(v,'encore','encore',r.encore,2150)
  enter('gift')
  if(speed===1)sound('gift',r.key)
  await wait(v,motion.matches?1200:2240)
}

async function showPrint(v,canvas){
  stillHere(v)
  if(!canvas){
    enter('recovery',v.person.gift,v.ticket.note)
    await wait(v,5000)
    return
  }
  const output=$('print')
  output.width=canvas.width;output.height=canvas.height
  output.getContext('2d').drawImage(canvas,0,0)
  $('giftTitle').textContent=v.person.name+'送你的纪念票'
  drawCode($('qr'),v.ticket)
  $('save').querySelector('span').textContent=v.rehearsal?'彩排票存到本机':'票面保存到本机'
  $('save').onclick=()=>saveCanvas(output,v.ticket.gift+'-'+v.ticket.code)
  output.setAttribute('aria-label',v.ticket.gift+'，'+v.ticket.note)
  enter('ticket')
  if(speed===1)sound('ticket')
  const seconds=v.rehearsal?9:20
  timing(seconds*1000)
  for(let remaining=seconds;remaining>0;remaining--){
    $('hint').textContent='可用手机拍下完整票面 · '+remaining+' 秒后告别'
    await wait(v,1000)
  }
}

function photoTick(v,now){
  if(v!==visit)return
  if(!v.poseStart){
    v.poseStart=now;v.lastNumber=null
    enter('pose','看看镜头里的自己','手可以放下来啦，找个喜欢的姿势')
    source(v.rehearsal?'自动彩排 · 合影示意':'镜像预览 · 仅在本机显示',!v.rehearsal)
    $('studioCaption').textContent=v.rehearsal?'青岛留影':'实时同框'
  }
  const arrange=v.rehearsal?2400:6200
  const seconds=v.rehearsal?3:5
  const left=(arrange+seconds*1000)-(now-v.poseStart)*speed
  if(left>seconds*1000)return
  if(left<=0){
    // Only a recently decoded, consented frame can complete the countdown.
    v.send?.('taken')
    return
  }
  if(phase!=='countdown'){
    enter('countdown','准备好啦，看镜头','')
    $('studioCaption').textContent='保持姿势'
  }
  const n=Math.ceil(left/1000)
  if(n!==v.lastNumber){
    $('countdown').textContent=String(n)
    if(speed===1)sound('countdown')
    v.lastNumber=n
  }
}

async function offerPhoto(v) {
  const r=v.person,real=status.mode!=='demo'&&!v.rehearsal
  if(!real&&!v.rehearsal)return
  try{
    const view=await studio(r,$('viewfinder'),actors,!!v.rehearsal)
    stillHere(v)
    v.studio=view
    source(v.rehearsal?'自动彩排 · 合影示意':announcements[status.mode]+' · 合影邀请',!v.rehearsal)
    $('studioCaption').textContent=v.rehearsal?'合影示意':'正在等待画面'
    if(v.rehearsal){
      const art=await picture('/scenes/rehearsal.png')
      stillHere(v)
      view.paint(art)
    }
    await line(v,'invite','invite',r.invite)
    enter('offer','想和我合影吗？',v.rehearsal?'模拟三人比 V 确认':'每个人在脸旁比 V 三秒，不做就跳过')
    let result
    if(v.rehearsal){
      for(let tick=0;tick<16;tick++){
        stillHere(v)
        gauges([0,1,2].map(i=>Math.max(0,Math.min(100,Math.round(100*(tick-i)/13)))),true)
        await wait(v,185)
      }
      photoTick(v,performance.now())
      const display=setInterval(()=>photoTick(v,performance.now()),Math.max(16,80/speed))
      try{result=await input(v,6400,null,'taken')}
      finally{clearInterval(display)}
    }else{
      source(announcements[status.mode]+' · 等待每个人同意')
      result=await input(v,72500,'booth')
    }
    stillHere(v)
    if(result.event!=='taken'){
      if(result.event==='unavailable'){
        source('镜头暂不可用 · 跳过合影')
        enter('recovery','这次先收一份礼物吧')
        await wait(v,1800)
      }
      return
    }
    if(speed===1)sound('shutter')
    enter('postcard','我们在青岛见过面')
    source(v.rehearsal?'自动彩排 · 合影示意':'合影仅本次可见')
    $('studioCaption').textContent='青岛留影'
    $('photoSave').hidden=!!v.rehearsal
    $('photoSave').onclick=()=>saveCanvas($('viewfinder'),'青岛合影-'+Date.now())
    const seconds=v.rehearsal?3:16
    timing(seconds*1000)
    for(let left=seconds;left>0;left--){
      $('hint').textContent=v.rehearsal?'接下来，住客会送出一份回礼':'可用手机拍下合影 · '+left+' 秒后清除画面'
      await wait(v,1000)
    }
  }catch(error){
    if(v!==visit||error===cancelled)throw cancelled
    enter('recovery','合影没有拍成，回礼照常送出')
    await wait(v,1600)
  }finally{
    if(v===visit){
      v.studio?.dispose();v.studio=null
      $('photoSave').onclick=null
      $('countdown').textContent=''
      $('mirror').hidden=true
      source(v.rehearsal?announcements.demo:announcements[status.mode])
    }
  }
}

async function cycle(instant=false){
  endVisit()
  const v=visit={id:crypto.randomUUID(), controller:new AbortController(),instant}
  try {
    const arrival=await atDoor(v)
    stillHere(v)
    await welcome(v,arrival)
    await question(v)
    if(!v.declined)await offerPhoto(v)
    await gift(v)
    await showPrint(v,await v.image)
    await line(v,'goodbye','goodbye',v.person.goodbye,2650)
    enter('return')
    await wait(v,motion.matches?650:3420)
    stillHere(v)
    round++
  } catch(e){
    if(v!==visit||e===cancelled)return
    console.warn('Restarting session',e?.message||'unavailable')
    source('展台正在恢复')
    enter('door','正在重新连接本机服务')
    await new Promise(resolve=>setTimeout(resolve,2400))
    if(v!==visit)return
  }
  if(v===visit)cycle()
}

async function stationInfo(){
  const response=await fetch('/api/status',{signal:AbortSignal.timeout(4500)})
  if(!response.ok)throw new Error('Station offline')
  const data=await response.json()
  if(data.app!=='knock-qingdao-v6')throw new Error('Wrong station version')
  return data
}
async function modal(id){
  if(!status||document.querySelector('dialog[open]'))return
  const token=++modalToken
  endVisit();enter('door','叩门有礼 · 青岛')
  source('展台暂停 · 未采集')
  $(id).showModal()
  $(id).onclose=()=>{
    ++modalToken
    $('collection').replaceChildren()
    cycle()
  }
  if(id==='help'){
    $('device').textContent=(status.mode==='demo'?'本机彩排，不启用传感器。':announcements[status.mode]+'互动，现场识别敲击和手势。')+
      (status.mode==='demo'?'彩排用模拟对话与示意图。':'前台持续显示本机镜像，敲门和回答时启用麦克风。可说“关掉摄像头”。')+` ElevenLabs · ${status.speech.clips.length}/${status.speech.total} 句，未配音时显示字幕。`
    return
  }
  const album=collection(), list=$('collection')
  list.replaceChildren()
  for(const r of people) {
    const ticket=album[r.key]
    if(!ticket)continue
    try {
      const sheet=await ticketImage(ticket,r)
      if(modalToken!==token)return
      const button=document.createElement('button')
      button.append(sheet);button.setAttribute('aria-label','保存'+r.gift)
      button.onclick=()=>saveCanvas(sheet,ticket.gift+'-'+ticket.code)
      list.append(button)
    }catch { /* A damaged older entry should not hide other stubs. */ }
  }
  if(!list.childElementCount)list.textContent='还没有收藏，亲手敲一次门吧。'
}

function tap(){
  if(phase==='door')knock()
  if(phase==='action')visit?.send?.('touch')
}
$('stageTouch').onclick=tap
$('action').onclick=tap
$('first').onclick=()=>visit?.send?.('first')
$('second').onclick=()=>visit?.send?.('second')
$('album').onclick=()=>modal('book')
$('volume').onclick=toggleSound
window.addEventListener('pagehide',endVisit)
window.addEventListener('pageshow',e=>{if(e.persisted)location.reload()})
document.addEventListener('visibilitychange',()=>{
  // Stop live inputs when the exhibit is backgrounded. Do not record from a hidden tab.
  if(!status||status.mode==='demo'||document.querySelector('dialog[open]'))return
  if(document.hidden){endVisit();enter('door','展台已暂停');source('未采集')}
  else if(!visit)cycle()
})
window.addEventListener('keydown',event=>{
  if(!status||event.repeat||event.ctrlKey||event.altKey||event.metaKey||document.querySelector('dialog[open]'))return
  const k=event.key.toLowerCase()
  if((k===' '||k==='enter')&&document.activeElement?.matches('button:not(#stageTouch)'))return
  if(k==='f1'){event.preventDefault();modal('help')}
  else if(k==='escape'){nextKey=null;cycle()}
  else if(k==='m')toggleSound()
  else if(k==='b')modal('book')
  else if(k==='s'&&!$('keepsake').hidden)$('save').click()
  else if(k==='s'&&phase==='postcard'&&!visit.rehearsal)$('photoSave').click()
  else if([' ','enter'].includes(k)){
    event.preventDefault()
    if(['listen','offer','pose','countdown'].includes(phase))visit?.send?.('skip')
    else tap()
  }
  else if(['choice','listen'].includes(phase)&&['arrowleft','arrowright'].includes(k)){
    event.preventDefault();visit.send?.(k==='arrowleft'?'first':'second')
  }
  else if(status.mode==='demo'&&/^[1-4]$/.test(k)){
    nextKey=people[Number(k)-1].key
    auto=true;cycle(true)
  }
  else if(status.mode==='demo'&&k==='d'){
    auto=!auto;nextKey=null;cycle()
    toast(auto?'已切换到自动彩排':'已切换到手动体验')
  }
})

async function boot(){
  try{
    const info=await stationInfo()
    people=info.residents
    status=info
    setCast(info.speech)
    auto=info.mode==='demo'&&params.get('mode')!=='manual'
    if(info.mode==='demo'){
      const key=params.get('ip')
      if(people.some(p=>p.key===key))nextKey=key
      speed=Math.max(.5,Math.min(12,Number(params.get('speed'))||1))
    }
    try {initSound()}catch { $('volume').hidden=true }
    if(!document.hidden||status.mode==='demo')cycle()
    actors=await visual
    if(actors){
      $('actor').dataset.render='portrait'
      if(visit?.person)actors.show(visit.person.key)
    }
    for(const p of people){
      picture('/scenes/'+p.key+'.webp').catch(()=>{})
      picture('/portraits/'+p.key+'.png').catch(()=>{})
    }
    if(actors && auto){
      try { await actors.warm(nextKey||deck[0]||'taoist') }catch { /* Transparent GLB portrait is already available. */ }
    }
  }catch(e){
    if(status)return
    $('caption').textContent='正在连接本机展台…'
    setTimeout(boot,2600)
  }
}
boot()
