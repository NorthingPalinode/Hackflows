import { ambience } from './effects.js'
import { picture, travelPage, finale, collection, zoomCode } from './ticket.js'
import { camera } from './camera.js'
import { studio } from './studio.js'
import { photoDesk } from './postcard.js'
import { initSound, toggleSound, sound, residentVoice } from './sound.js'
import { album, facade, steps, knowledge, icon, target, handDots, worldPath, portraitPath } from './graphics.js'
import { reward as rewardShow, dimSkyline, knockBack, aimTail } from './show.js'
import { words, curly, emphasis, setWrapped } from './text.js'
import { judge } from './judge.js'

const $=id=>document.getElementById(id)
const body=document.body
const params=new URLSearchParams(location.search)
const demoVoice=params.get('voice')==='1'
const arMode=params.get('ar')==='1'
const motion=matchMedia('(prefers-reduced-motion: reduce)')
const effects=ambience($('fx'))
const visual=import('./actor.js').then(m=>m.stage($('model'),$('actor'))).catch(()=>null)
const cancelled=Symbol('cancelled')
const titles={demo:'自动彩排 · 无采集',manual:'手动彩排 · 无采集',desktop:'本机互动',board:'松果 CAM',hardware:'机关联调 · 无音视频采集'}
let station,actors,visit,paused,group,auto=false,speed=1,nextKey,phase='boot',noticeTimer,typing,litArt,finishLine=()=>{}
const AUTO_MS=3000
const rehearsalAuto=()=>station?.mode==='demo'&&auto
const label=()=>titles[station.mode==='demo'&&!auto?'manual':station.mode]
// Camera and photo choices belong to the whole group, not one resident.
const fresh=()=>({id:crypto.randomUUID(),met:[],stamps:{},cards:[],next:null,noCamera:false,noPhoto:false})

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
const TALKING=['greeting','relay','intro','ask','answer','fact','declined','story','action','reward','encore','miss','invite','refer','goodbye','last']
function enter(name,index){
  phase=name
  body.dataset.phase=name
  body.dataset.layout=['fact','action'].includes(name)?'compact':'regular'
  const preview=!!visit?.camera&&['invite','offer'].includes(name)
  const studio=preview||['pose','countdown','postcard'].includes(name)
  body.toggleAttribute('data-arranging',preview)
  if(preview)visit.camera.show()
  body.toggleAttribute('data-studio',studio)
  $('door').hidden=!['door','knockback','opening','return','paused'].includes(name)
  $('stageTouch').hidden=$('welcome').hidden=name!=='door'||auto
  $('notebook').hidden=!['stamp','finale'].includes(name)
  $('giftPanel').hidden=name!=='gift'
  if($('notebook').hidden){$('notebook').replaceChildren();$('notebook').classList.remove('zoomCode')}
  $('mini').hidden=!visit?.camera||studio||['offer','stamp','finale','return','opening','knockback','reward'].includes(name)
  $('mirror').hidden=!studio
  $('countdown').hidden=name!=='countdown'
  $('heading').hidden=!['intro','greeting','relay'].includes(name)
  $('dialogue').hidden=!TALKING.includes(name)||(studio&&name!=='invite')
  $('slip').hidden=name!=='answer'
  if($('slip').hidden)$('said').textContent=''
  $('listening').hidden=name!=='listen'
  if(name!=='listen')$('words').textContent=''
  if(name!=='fact')$('card').hidden=true
  $('action').hidden=name!=='action'||rehearsalAuto()
  $('consent').hidden=name!=='offer'
  $('claimGift').hidden=rehearsalAuto()
  $('steps').hidden=index==null
  if(index!=null)steps(index,visit.round)
  if(name!=='listen')delete body.dataset.hearing
  $('album').hidden=['paused','finale','knockback'].includes(name)
  effects(name,visit?.person,speed)
  actors?.cue(name)
}
function check(v){
  if(v!==visit||v.controller.signal.aborted)throw cancelled
}
// Whatever the server reports about the group's privacy choices is sticky for the session.
function adopt(result){
  const flags=[result?.session,result?.flags,result?.opening?.session].filter(x=>x&&typeof x==='object')
  for(const f of flags){
    if(f.noCamera)group.noCamera=true
    if(f.noPhoto)group.noPhoto=true
  }
}
function topicFor(v,index){
  const ids=v?.topicIds||[]
  return v?.person?.topics?.find(item=>item.id===ids[index])||v?.person?.rounds?.[index]
}
function cardFor(person,id){
  return person?.topicCards?.[id]||person?.cards?.[id]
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
    adopt(data)
    return data
  }
}

// A sensor, skip key and timer compete for one step. No stale poll may touch the next one.
function step(v,ms,{op,extra,skip,tick,feedback,until}={}){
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
    if(skip)v.send=(event,details)=>finish({event:event??skip,...details})
    const expire=()=>finish({event:'timeout'})
    if(until)until.then(deadline=>{
      if(active)timeout=setTimeout(expire,Math.max(0,deadline-performance.now()))
    })
    else if(ms)timeout=setTimeout(expire,ms/(op?1:speed))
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
    visit.show?.stop()
    visit.controller.abort()
    visit.camera?.close()
    visit.studio?.dispose()
    if(visit.viewPending)release(visit,'unview')
    visit=null
  }
  cancelAnimationFrame(typing)
  actors?.hide()
  actors?.mood('neutral')
  $('actor').hidden=true
  $('viewfinder').width=$('viewfinder').height=1
  $('notice').hidden=true
  $('checks').replaceChildren()
  $('line').replaceChildren()
  $('line').removeAttribute('aria-label')
  $('card').replaceChildren()
  delete $('card').dataset.card
  delete body.dataset.key
  judge.reset()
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
  if(n)judge.knock(n===1?'咚':'咚咚')
}
// Taps are buffered: a double knock while the door is still getting ready is kept, not lost.
function knock(){
  const v=visit
  if(phase!=='door'||!v||v.opening)return
  clearTimeout(v.single)
  if(v.knocked){
    v.gap=(performance.now()-v.firstKnock)/1000
    hit(2)
    if(v.send)v.send('tap')
    else v.pendingTap=true
  }else{
    hit(1);v.knocked=true;v.firstKnock=performance.now()
    v.single=setTimeout(()=>{v.knocked=false;hit(0)},1900)
  }
}

async function setupCamera(v){
  if(!arMode&&!v.demo&&station.preview&&station.online&&!v.noCamera&&!group.noCamera&&!v.photoStarted){
    v.viewPending=true
    const result=await request(v,'view').catch(()=>null)
    check(v)
    v.viewPending=false
    if(result?.event==='view')v.camera=camera(v,()=>phase)
    else release(v,'unview')
  }
}

function linger(){
  // A gentle ring that empties while the door waits for the same group.
  const ring=$('lingerRing'), holder=$('linger')
  holder.hidden=!group.met.length||!group.expires
  if(holder.hidden)return
  const left=Math.max(0,group.expires-Date.now())
  ring.style.animation='none';void ring.getBoundingClientRect()
  ring.style.animation=`linger ${left}ms linear forwards`
  ring.style.strokeDashoffset=String(100-100*left/90000)
  ring.style.setProperty('--from',String(100-100*left/90000))
}

async function door(v,instant){
  facade(station,group);album(station,group)
  const n=group.met.length
  v.welcome=v.demo&&!auto?'轻触门环，或按两次空格':n?'再敲两下，见下一位住客':'站到门前，轻敲桌面两下'
  $('doorHint').textContent=n?`第 ${n+1}/${station.ring.length} 位住客 · 门还为你们开着`:'一次遇见一位住客 · 约 4 分钟 · 一至三人一起'
  hit(0)
  enter('door')
  source(label())
  if(n){
    group.expires??=Date.now()+90000
    v.expiry=setTimeout(()=>reset(),Math.max(0,group.expires-Date.now()))
    linger()
    await request(v,'outside')
  }else $('linger').hidden=true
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
    else if(!v.demo)source('麦克风暂时没接上 · 也可以轻触门环两次')
    const delay=instant?240:automatic?AUTO_MS:group.next?7300:5400
    const result=v.pendingTap?{event:'tap'}:await step(v,live?105500:automatic?delay:v.demo?0:9500,{
      op:live?'listen':null,skip:'tap',
      tick:automatic?elapsed=>{
        if(elapsed>=delay-620&&!v.knocked){hit(1);v.knocked=true;v.firstKnock=performance.now()}
        judge.level(elapsed>=delay-640&&elapsed<delay-560||elapsed>=delay-200?.85:.04+.03*Math.random())
      }:null,
      feedback:({marker,level})=>{
        if(marker)source(label()+' · 正在听敲门声',true)
        judge.level(level??(marker==='first'?.9:.05))
        if(!v.knocked)hit(marker==='first'?1:0,true)
      }
    })
    v.pendingTap=false
    check(v)
    if(result.topicIds)v.topicIds=result.topicIds
    if(result.complete)return result
    if(result.event==='open'||result.event==='tap'||automatic){
      clearTimeout(v.expiry);clearTimeout(v.single);group.expires=null
      v.opening=true
      hit(2,!automatic)
      if(result.event==='open')return result
      const key=nextKey;nextKey=null
      const opened=await request(v,result.event==='tap'?'tap':'demo',key?{resident:key}:{})
      if(opened.topicIds)v.topicIds=opened.topicIds
      return opened
    }
    if(result.event==='unavailable'||!live&&!v.demo){
      source('麦克风暂时没接上 · 正在重新连接')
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

function writeLine(v,text,next){
  text=curly(text)
  const question=phase==='ask'
  const ended=Promise.resolve(v.voice?.speak(text,curly(next)))
  const line=$('line')
  cancelAnimationFrame(typing)
  line.replaceChildren()
  line.setAttribute('aria-label',text)
  $('dialogue').classList.toggle('question',question)
  $('speaker').textContent=question?(topicFor(v,v.round)?.kind==='quiz'?'考考你':v.person.name+'问你'):v.person.name
  $('skipHint').textContent=v.demo?'空格可跳过':'说“跳过”或按空格'
  const marks=[...text.matchAll(emphasis)].slice(0,2).map(m=>[m.index,m.index+m[0].length])
  const glyphs=[]
  let offset=0
  // Lines break only between words; punctuation stays with the word before it.
  for(const word of words(text)){
    const box=document.createElement('span')
    box.className='w'
    for(const ch of word){
      const bright=marks.some(([a,b])=>offset>=a&&offset<b)
      const el=document.createElement(bright?'mark':'span')
      el.textContent=ch;el.className='waiting';el.setAttribute('aria-hidden','true')
      box.append(el);glyphs.push(el)
      offset+=ch.length
    }
    line.append(box)
  }
  requestAnimationFrame(()=>aimTail(v.person?.key))
  const start=performance.now()
  let count=0
  // A skip completes the line at once instead of cutting it off.
  finishLine=()=>{cancelAnimationFrame(typing);for(const g of glyphs)g.className='';count=glyphs.length}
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
  return {start,ended,typed:motion.matches?0:glyphs.length/.03,fallback:start+dwell(text)/speed}
}
const dwell=text=>Math.max(2800,1200+Array.from(text).length*200)
// Use absolute times: typing, card reading and gestures may already have taken
// part (or all) of this line. Only silent lines need the text reading timer.
async function waitLine(v,line,{minimum=0,fallback=line.fallback}={}){
  if(rehearsalAuto()){
    await wait(v,AUTO_MS,true)
    v.voice?.skip()
    return {event:'timeout'}
  }
  const until=line.ended.then(end=>Math.max(minimum,end==null?fallback:end+120))
  const action=await step(v,0,{until,skip:'skip'})
  check(v)
  if(action.event!=='timeout')v.voice?.skip()
  return action
}
async function say(v,name,index,text=v.person.lines[name],next){
  check(v)
  enter(name,index)
  await waitLine(v,writeLine(v,text,next))
}

async function welcome(v){
  const person=v.person=station.script[v.arrival.resident], key=person.key
  if(!v.demo||demoVoice)v.voice=residentVoice(key,v.controller.signal)
  body.dataset.key=key
  $('land').src=worldPath(key)
  $('portrait').src=portraitPath(key)
  $('who').textContent=person.name;$('place').textContent=person.place
  $('count').textContent=`第 ${Math.min(station.ring.length,group.met.filter(k=>k!==key).length+1)}/${station.ring.length} 位住客`
  $('actor').hidden=false
  album(station,group,key)
  actors?.show(key,speed)
  actors?.mood('neutral')
  if(!v.introduced&&!v.knockedBack){
    // The door answers the visitors' knock, then opens.
    enter('knockback')
    await Promise.race([knockBack({gap:v.gap||.42,speed,resident:key,play}),
      new Promise((_,fail)=>v.controller.signal.addEventListener('abort',()=>fail(cancelled),{once:true}))])
    check(v)
    v.knockedBack=true
  }
  enter('opening');play('open')
  if(v.introduced){
    source(label())
    return
  }
  const camera=!v.noCamera&&!group.noCamera
  if(!v.demo)source(camera?label()+' · 数一数几位朋友，不拍照':'镜头已停用',camera)
  // Always ask: the server picks the opening and the relay even when the camera is off
  // (it then skips the head count and answers with count 0).
  const [result]=await Promise.all([
    step(v,11000,{op:'party'}).then(result=>{
      const greeting=result?.opening?.text||person.lines[v.arrival.from?'from.'+v.arrival.from:'hello']
      v.voice?.prepare(curly(greeting))
      return {...result,greeting}
    }),
    wait(v,motion.matches?140:2240)
  ])
  check(v)
  v.party=result?.count||0
  source(v.demo?label():v.party?label()+' · '+v.party+' 人同行':'本机对白')
  actors?.mood('happy')
  // A tag the previous resident heard (never the visitor's words) travels with the group.
  const relay=result?.relay?.text||result?.opening?.relay?.text
  await say(v,'greeting',0,result.greeting,relay||person.lines.intro)
  if(relay)await say(v,'relay',0,relay,person.lines.intro)
  actors?.mood('neutral')
  await say(v,'intro',0,person.lines.intro,topicFor(v,v.round).ask)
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
  judge.caption(heard);judge.level(level)
  $('timeLeft').style.width=Math.max(0,100*(1-(elapsed||0)/22000))+'%'
  for(const [i,bar] of [...$('wave').children].entries()){
    const a=.23+.77*Math.abs(Math.sin(i*3.86+(motion.matches?0:performance.now()/152)))
    bar.style.height=(8+Math.round(a*39*Math.sqrt(Math.min(1,level||0))))+'px'
  }
  if(!v.demo)source(thinking?'想一想怎么回答你':'声音只在本机识别 · 不保存',!thinking)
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
    const duration=auto?AUTO_MS:18000
    result=await step(v,duration,{skip:2,tick:elapsed=>{
      const count=auto?Math.max(0,Math.floor((elapsed-560)*item.demo.length/3050)):0
      listenFeedback(v,{marker:auto&&count?'speaking':'ready',heard:item.demo.slice(0,count),
        level:auto?.52+.42*Math.sin(elapsed/235):0,elapsed:22000*elapsed/duration})
    }})
  }else{
    result=await step(v,62500,{op:'talk',extra:{round:v.round,topicId:v.topicIds?.[v.round]},skip:2,feedback:p=>listenFeedback(v,p)})
  }
  check(v)
  if(result.event==='declined'){
    v.declined=group.noPhoto=true
    if(result.noCamera){
      v.noCamera=group.noCamera=true;v.camera?.close();v.camera=null
    }
    $('listening').hidden=true
    $('words').textContent=''
    source(v.noCamera?'镜头已关闭':'这次不拍照')
    actors?.mood('happy')
    await say(v,'declined',1,v.noCamera?'镜头关好啦，咱们接着聊。':'好呀，这次就不拍照了。')
  }
  if(result.event!=='answered'){
    const choice=Number.isInteger(result.event)?result.event:v.demo&&auto?undefined:2
    result=await request(v,'talk',{round:v.round,topicId:v.topicIds?.[v.round],choice})
  }
  source(v.demo?label():label()+' · 本机对白')
  judge.path(result.path,{branch:result.reply?.id||'',quiz:result.verdict||'',free:'不超过 22 字 · 不讲事实',silent:'直接讲知识点'}[result.path]||'')
  return result
}

async function question(v){
  const item=topicFor(v,v.round)
  actors?.mood('neutral')
  await say(v,'ask',1,item.ask)
  const result=await listen(v,item)
  check(v)
  const card=cardFor(v.person,result.card)
  const facts=result.facts.length?result.facts:[{text:card.title}]
  // Every audible visitor answer gets an in-character response first. The
  // backend supplies `feedback` for answers that do not match a scripted branch.
  const feedback=result.feedback?.text?result.feedback:result.reply
  if(feedback?.text){
    setWrapped($('said'),result.heard.join(' · ').slice(0,30))
    const verdict={near:'差一\n点点',right:'答对\n啦！',low:'再高\n一点',high:'再低\n一点',close:'很接\n近！'}[result.verdict]
    $('verdict').hidden=!verdict
    $('verdict').textContent=verdict||''
    actors?.mood(['low','high','near'].includes(result.verdict)?'oops':'happy')
    await say(v,'answer',1,feedback.text,facts[0].text)
  }
  result.heard=[]
  actors?.mood('neutral')
  play('page')
  knowledge(result.card,v.person,result.cardData)
  const following=topicFor(v,v.round+1)?.ask||(!group.noCamera&&!v.noCamera?v.person.lines['action.story']:'')
  let shown=false,readUntil=0
  for(const [i,fact] of facts.entries()){
    check(v)
    // The seal's first fact is about wishes. Its wildlife card belongs to the next line.
    const show=result.card!=='taoist-1'||fact.id!=='r1.fact'
    enter('fact',1)
    $('card').hidden=!shown
    // The line says the hook; the card slides in once it has been said, carrying the numbers.
    const line=writeLine(v,fact.text,facts[i+1]?.text||following)
    if(show&&!shown){
      const action=await wait(v,line.typed+420,true)
      check(v)
      // A first skip only brings the card in early; the next one moves on.
      if(action.event==='skip')finishLine()
      $('card').hidden=false;shown=true
      readUntil=performance.now()+Math.max(4200,Array.from(card.body||'').length*120)/speed
      play('choice')
    }
    // One reading window per card. Narration already gives time to read along.
    const last=i===facts.length-1
    const action=await waitLine(v,line,{fallback:Math.max(line.fallback,last?readUntil:0)})
    if(action.event==='collect'){
      v.voice?.prepare(curly(following))
      break
    }
  }
  check(v)
  if(result.card==='wind-3h'||result.card==='wind-3'){
    group.cards=group.cards.filter(id=>id!=='wind-3h'&&id!=='wind-3')
  }
  if(!group.cards.includes(result.card))group.cards.push(result.card)
  if(!motion.matches&&!$('card').hidden){
    const card=$('card'),slot=document.querySelector('.slot.now')
    if(slot){
      const a=card.getBoundingClientRect(),b=slot.getBoundingClientRect()
      const zoom=$('stage').getBoundingClientRect().width/1920
      const dx=(b.x-a.x+(b.width-a.width)/2)/zoom,dy=(b.y-a.y+(b.height-a.height)/2)/zoom
      const flight=card.animate([{transform:'none'},{transform:'translate('+dx+'px,'+dy+'px) rotate(7deg) scale(.056)',opacity:.45}],
        {duration:645/speed,easing:'cubic-bezier(.6,.01,.35,.98)',fill:'forwards'})
      try{await wait(v,650)}finally{flight.cancel()}
      check(v)
      slot.classList.remove('collect');void slot.offsetWidth;slot.classList.add('collect')
    }
  }
  play('choice')
  $('card').hidden=true
}

function palmFrom(packet){
  let pts=packet?.hand||packet?.points
  if(!Array.isArray(pts)||!pts.length)return null
  if(!Array.isArray(pts[0]))return null
  const [w,h]=packet.size||packet.frame||[640,480]
  if(pts.some(([x,y])=>x>1.5||y>1.5))pts=pts.map(([x,y])=>[x/w,y/h])
  judge.hand(pts)
  const ids=pts.length>=21?[0,5,9,13,17]:pts.map((_,i)=>i)
  const x=ids.reduce((s,i)=>s+pts[i][0],0)/ids.length, y=ids.reduce((s,i)=>s+pts[i][1],0)/ids.length
  // The visitor sees a mirror, so screen x is the camera's x flipped.
  return {x:(1-x)*1920,y:y*1200}
}
function gestureFeedback(v,packet,done=false){
  const {marker,checks}=packet
  if(!marker&&!done)return
  const palm=palmFrom(packet)
  if(palm)v.palm=palm
  const percent=done?100:Math.min(99,checks?.[0]||0)
  $('progressRing').setAttribute('stroke-dashoffset',100-percent)
  $('action').classList.toggle('done',done)
  // Success copy appears only after the sensor confirms, never at 95 %.
  $('gestureHint').textContent=done?'收到啦！':percent?'看见你的手啦 · 再保持 '+Math.max(1,Math.ceil((100-percent)*.03))+' 秒':
    ({present:'看见手啦，跟着我做',hold:'保持住，数完就好',closer:'手掌朝镜头推近一点',reverse:'向左再向右挥回来'})[marker]||'请一位朋友举手，让整只手入镜'
  if(!v.demo)source(label()+' · 识别手势',true)
}
async function gesture(v){
  const p=v.person
  if(v.noCamera||group.noCamera)return
  await say(v,'story',2,p.lines['action.story'],p.lines.action)
  $('gesture').innerHTML=target(p.key)
  $('prompt').textContent=p.prompt
  $('gestureHint').textContent=v.demo?'正在模拟游客动作':'镜头准备中'
  $('action').classList.remove('done')
  if(!v.demo)source(label()+' · 准备识别手势')
  enter('action',2)
  const instruction=writeLine(v,p.lines.action)
  const result=await step(v,v.demo?AUTO_MS:36500,{op:v.demo?null:'gesture',skip:'skip',
    feedback:packet=>gestureFeedback(v,packet),
    tick:v.demo?elapsed=>gestureFeedback(v,{marker:'present',checks:[Math.round(Math.min(100,Math.max(0,elapsed-1240)/32))]}):null})
  check(v)
  const done=v.demo&&result.event!=='skip'?await request(v,'gesture'):result
  check(v)
  const success=done.event==='done'
  v.voice?.prepare(curly(success?p.lines.reward:p.lines['action.miss']))
  if(success){
    gestureFeedback(v,{marker:'hold'},true)
    play('choice')
    const confirmed=performance.now()+700/speed
    await waitLine(v,instruction,{minimum:confirmed,fallback:confirmed})
  }else if(done.event==='skip'){
    v.voice?.skip()
  }else{
    await waitLine(v,instruction)
  }
  source(v.demo?label():'识别结束 · 不保存画面')
  const invite=v.declined||group.noPhoto||group.noCamera||v.photoStarted?'':invitation(v)
  if(success){
    play('reward')
    enter('reward',2)
    v.show=rewardShow(p.key,{speed,target:v.palm,lit:litArt,play})
    const reward=writeLine(v,p.lines.reward,p.lines.encore)
    try{
      // Let the reward animation finish alongside the line.
      await waitLine(v,reward,{minimum:motion.matches?0:reward.start+3400/speed})
    }finally{
      if(p.key!=='wind'){v.show?.stop();v.show=null}
    }
    actors?.mood('happy')
    await say(v,'encore',2,p.lines.encore,invite)
    if(v.show){v.show.stop();v.show=null;dimSkyline()}
  }else{
    // Only the sage's miss has a prop beat: "还好是云做的墙".
    if(p.key==='taoist')v.show=rewardShow(p.key,{speed,play})
    try{await say(v,'miss',2,p.lines['action.miss'],invite)}
    finally{v.show?.stop();v.show=null}
  }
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
  $('hint').textContent=connection?'画面停了一下，回来后重新倒数':'站位变了，请重新确认'
  enter('offer',3)
  source(label()+' · 倒计时先停一下',true)
}
function photoTick(v,now,jpeg){
  if(!v.poseStart){
    v.poseStart=now;v.lastNumber=null
    enter('countdown',3)
    source(v.demo?'彩排示意 · 无采集':'镜像预览 · 仅在本机显示',!v.demo)
    $('studioCaption').textContent='保持比耶 · 右上角倒计时 3 秒'
  }
  const seconds=3
  const left=seconds*1000-(now-v.poseStart)*speed
  if(left<=0){
    // Only a freshly decoded, consented frame may complete this step.
    v.photoFrame=jpeg
    v.send?.('taken',{jpeg})
    return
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
  if(marker!=='live'||!checks?.length||!checks.some(x=>x===100)){
    pauseMirror(v,marker==='paused');gauges(checks)
    $('hint').textContent=({center:'请站在镜头中央，靠近一点',crowd:'最多三位，请旁观的朋友移到画面外',
      paused:'画面停了一下，请稍候',consenting:'任意一位朋友在脸旁比 V，保持三秒'})[marker]||'任意一位朋友在脸旁比 V，保持三秒'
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
  photoTick(v,now,jpeg)
}

const invitation=v=>v.arrival.from?'一起合个影吧？':v.person.lines.invite
async function waitForArPhoto(v,ms=AUTO_MS){
  const deadline=performance.now()+ms
  let after=0
  try{
    const meta=await fetch('/api/ar-photo-meta?ts='+Date.now(),{cache:'no-store',signal:AbortSignal.any([v.controller.signal,AbortSignal.timeout(900)])})
    if(meta.ok)after=Number((await meta.json()).mtime_ns)||0
  }catch{}
  while(performance.now()<deadline){
    check(v)
    try{
      const response=await fetch('/api/ar-photo?after='+after+'&ts='+Date.now(),{cache:'no-store',signal:AbortSignal.any([v.controller.signal,AbortSignal.timeout(1200)])})
      if(response.ok){
        const frame=await createImageBitmap(await response.blob())
        check(v)
        return frame
      }
    }catch{}
    await wait(v,220)
  }
  return null
}
async function photo(v){
  if(v.declined||group.noPhoto||group.noCamera||v.photoStarted)return
  v.photoStarted=true
  try{
    const view=await studio(v.person,$('viewfinder'),actors,v.demo)
    check(v);v.studio=view
    if(v.camera){
      $('studioCaption').textContent='正在等待画面'
      source('本机镜像预览 · 未拍照',true)
    }
    actors?.mood('happy')
    await say(v,'invite',3,invitation(v))
    const art=v.demo?await picture('/scenes/rehearsal.png'):null
    check(v)
    enter('offer',3)
    $('hint').textContent=v.demo?'模拟一位朋友比 V':'请站在镜头中央，任意一位朋友比 V 三秒'
    source(v.demo?label():'等一位朋友比 V 同意',!v.demo)
    let result
    if(arMode&&!v.demo){
      v.camera?.close();v.camera=null
      source('Unity AR 合影模块 · 等待三秒手势拍摄',true)
      const frame=await waitForArPhoto(v,AUTO_MS*3)
      if(frame){
        view.paint(frame);frame.close()
        result={event:'taken',ar:true}
      }else result={event:'unavailable'}
    }else if(v.demo){
      const confirm=await step(v,AUTO_MS,{skip:'skip',tick:ms=>gauges([0,1,2].map(i=>Math.max(0,Math.min(100,Math.round((ms-i*220)/30)))))})
      check(v)
      if(confirm.event==='skip')return
      view.paint(art)
      photoTick(v,performance.now())
      result=await step(v,7500,{skip:'skip',tick:()=>photoTick(v,performance.now())})
    }else{
      result=await step(v,72500,{op:'booth',skip:'skip',feedback:(p,active)=>booth(v,p,active)})
    }
    check(v)
    if(result.event!=='taken'||(!result.ar&&!v.poseStart))return
    v.camera?.close();v.camera=null
    play('shutter')
    enter('postcard',3)
    $('studioCaption').textContent='用手机拍下这张明信片吧'
    source(v.demo?'彩排样片 · 无采集':'原始合影 · 仅在本机显示')
    if(result.ar){
      await wait(v,AUTO_MS,true)
    }else if(v.demo||station.seedream){
      const desk=photoDesk(v)
      try{
        if(v.demo){
          await desk.sample()
          check(v)
          await wait(v,rehearsalAuto()?AUTO_MS:8000,true)
        }else{
          source('原片已定格 · 正在后台合成温馨合影')
          const until=desk.generate(result.jpeg).then(ok=>{
            if(desk.active())source(ok?'原片与温馨合影 · 可用手机拍下':'原始合影 · 可用手机拍下')
            return performance.now()+(ok?30000:12000)
          })
          result.jpeg=null
          await step(v,0,{until,skip:'skip'})
        }
      }finally{desk.close()}
    }else await wait(v,16000,true)
  }catch(e){
    check(v)
    toast('合影没有拍成，回礼照常送出')
  }finally{
    if(visit===v){
      clearTimeout(v.frameExpiry)
      v.studio?.dispose();v.studio=null
      $('countdown').textContent=''
      $('mirror').hidden=true
      body.removeAttribute('data-arranging')
      source(label())
    }
  }
}

async function giveGift(v){
  v.camera?.close();v.camera=null
  enter('gift',4)
  actors?.mood('happy')
  const button=$('claimGift')
  const message=$('giftMessage')
  $('giftFrom').textContent=v.person.name
  $('giftPlace').textContent=v.person.place+' · 伴手礼'
  message.textContent=v.demo||!station.gifts?.enabled?'一起看看我为你准备的礼物吧！':'点一下领取按钮，再到下方取礼口拿礼物吧。'
  button.textContent='领取礼物'
  button.disabled=false
  source(label())
  const pose=$('giftPose')
  const useOK=!v.demo&&station.online&&!v.noCamera&&!group.noCamera
  pose.hidden=false
  pose.toggleAttribute('data-live',useOK)
  $('giftHand').innerHTML=target('ok')
  const hint=$('giftHint'),ring=$('giftProgress')
  message.textContent=useOK?'向镜头比 OK，保持 3 秒即可领取。':'礼物会自动进入发放流程。'
  if(useOK){
    hint.textContent='正在准备镜头…'
    const claim=await step(v,36500,{op:'ok',skip:'claim',feedback:packet=>{
      const percent=packet.checks?.[0]||0
      ring.setAttribute('stroke-dashoffset',100-percent)
      if(packet.marker)hint.textContent=percent?'保持 OK · 还需 '+Math.max(1,Math.ceil((100-percent)*.03))+' 秒':'请把手举到镜头前'
    }})
    check(v)
    if(claim.event!=='done'&&claim.event!=='claim'){
      pose.removeAttribute('data-live')
      ring.setAttribute('stroke-dashoffset',100)
      hint.textContent='识别已结束，礼物继续自动发放'
      message.textContent='礼物会自动进入发放流程。'
      await step(v,2600,{skip:'claim'})
    }
  }else{
    hint.textContent=v.demo?'彩排示意 · 不启用镜头':'镜头未启用，礼物会自动发放'
    await step(v,rehearsalAuto()?AUTO_MS:1800,{skip:'claim'})
  }
  check(v)
  pose.hidden=true
  button.disabled=true
  button.textContent='正在发放…'
  message.textContent='礼物正在送出，请稍候。'
  actors?.cue('gift-send')
  const sentAt=performance.now()
  const result=await request(v,'gift',{},12000)
  check(v)
  const state=result.gift?.state
  // Let a fast demo receipt finish the outward gesture; the request itself is sent only once.
  const received=state==='completed'||state==='disabled'
  if(received){
    const remaining=1400-(performance.now()-sentAt)*speed
    if(remaining>0)await wait(v,remaining)
    check(v)
  }
  actors?.cue(received?'gift-received':'gift-error')
  message.textContent=state==='completed'?'请从下方取礼口领取礼物。':
    state==='uncertain'?'发放状态待确认，请联系工作人员，不要重复领取。':
    state==='unavailable'?'礼物机关暂不可用，请联系工作人员。':'赠礼演示完成。'
  button.textContent='继续查看手账'
  button.disabled=false
    await step(v,rehearsalAuto()?AUTO_MS:2200,{skip:'continue'})
  check(v)
  button.disabled=true
}

async function finish(v){
  v.camera?.close();v.camera=null
  const result=await request(v,'stamp',{},12000)
  check(v)
  group.met=result.session.met
  group.cards=result.session.cards
  group.stamps[v.person.key]=result.stamp
  group.next=result.next
  v.sealed=true
  const farewell=result.finale?v.person.lines.finale:v.person.lines['refer.'+result.next]
  v.voice?.prepare(curly(farewell))
  actors?.mood('happy')
  enter('stamp',5)
  album(station,group)
  travelPage(v.person,group)
  source('电子手账 · 不含照片')
  play('page')
  const first=await wait(v,motion.matches?50:1110,true)
  check(v)
  if(first.event!=='skip')play('stamp')
  await wait(v,motion.matches?50:650)
  // The code grows by itself so a phone can read it; this beat is not skippable.
  zoomCode(true)
  await wait(v,rehearsalAuto()?AUTO_MS:6000)
  check(v)
  zoomCode(false)
  await wait(v,rehearsalAuto()?AUTO_MS:(motion.matches?2500:5600),true)
  if(result.finale){
    source(label())
    await say(v,'last',6,farewell)
    await ending(v)
    return
  }
  source(label())
  await say(v,'refer',6,farewell,v.person.lines.goodbye)
  await say(v,'goodbye',6)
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
  await finale(station,group,speed)
  check(v)
  let stamps=0
  source('四位住客都见过啦 · 谢谢你们来串门')
  await step(v,rehearsalAuto()?AUTO_MS:60000,{skip:'skip',tick:ms=>{
    if(stamps<group.met.length&&ms>1400+stamps*1150){play('stamp');stamps++}
  }})
  check(v)
  reset()
}

async function cycle(instant=false,resume=null){
  stop()
  if(document.hidden||document.querySelector('dialog[open]'))return
  const v=visit={id:crypto.randomUUID(),session:group.id,demo:station.mode==='demo',round:0,...resume,controller:new AbortController()}
  v.noCamera||=group.noCamera
  v.declined||=group.noPhoto
  try{
    if(group.met.length===station.ring.length)return await ending(v)
    if(!v.arrival)v.arrival=await door(v,instant)
    else await setupCamera(v)
    check(v)
    if(v.arrival.complete){
      // The server says this group has met everyone: show the ending if this screen
      // holds all four stamps, otherwise start a fresh group.
      if(station.ring.every(k=>group.stamps[k]))return await ending(v)
      return reset()
    }
    await welcome(v)
    while(v.round<3){
      await question(v)
      v.round++
    }
    if(!v.photoStarted)await gesture(v)
    await photo(v)
    check(v)
    await giveGift(v)
    await finish(v)
  }catch(e){
    if(visit!==v||e===cancelled)return
    console.warn('展台自动恢复',e?.name)
    stop();enter('paused');source('稍等一下，马上回来')
    await new Promise(resolve=>setTimeout(resolve,2200))
    if(!visit&&v.session===group.id)reset()
  }
}

function suspend(){
  const v=visit
  if(!v)return
  // Resume the same stop, excluding transcripts, pixels and partial consent.
  if(v.arrival&&!v.sealed){
    const {id,arrival,round,topicIds,declined,noCamera,photoStarted,introduced,party,knockedBack}=v
    paused={id,arrival,round,topicIds,declined,noCamera,photoStarted,introduced,party,knockedBack}
  }else if(!v.arrival&&!v.sealed){
    // A knock may already be on its way to the server. Keep the visit id so the
    // resident it reserved is the one who opens the door after the pause.
    paused={id:v.id}
  }
  stop()
  enter('paused');source('先歇一会儿 · 镜头和麦克风已关闭')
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
  else $('device').textContent=station.mode==='demo'?'本机彩排，不启用麦克风和镜头。':label()+'互动，镜像仅在本机预览，任意一位游客比耶即可合影。'
  $(id).showModal()
  $(id).onclose=()=>{
    $('collection').replaceChildren()
    resume()
  }
}
$('stageTouch').onclick=knock
$('album').onclick=()=>modal('book')
$('volume').onclick=toggleSound
$('action').onclick=()=>visit?.send?.('skip')
$('claimGift').onclick=()=>visit?.send?.()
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
  // The judges' layer sits on top and never touches the visitors' flow.
  if(key==='f2'){event.preventDefault();judge.toggle();return}
  if(dialog||document.hidden)return
  if(key==='f1'){event.preventDefault();modal('help')}
  else if(key==='m')toggleSound()
  else if(key==='b')modal('book')
  else if(key===' '||key==='enter'){
    if(phase==='postcard'&&document.activeElement.closest('#photoDesk button'))return
    if(phase==='gift'){
      // Generic skip keys must not accidentally claim a physical gift.
      if(document.activeElement!==$('claimGift'))event.preventDefault()
      return
    }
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
    auto=params.get('mode')!=='manual' || params.get('auto')==='1'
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
  // Optional painted night skyline for the wind's reward; otherwise windows light procedurally.
  for(const path of ['/art/v7/wind-lit.webp','/art/v7/wind-lights.png']){
    if(litArt)break
    await picture(path).then(()=>{litArt=path}).catch(()=>{})
  }
  if(actors&&nextKey)actors.warm(nextKey).catch(()=>{})
}
boot()
