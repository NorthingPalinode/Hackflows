const motifs = {
  brewer:[293.66,369.99,440,587.33],
  gull:[659.25,880,783.99,987.77],
  taoist:[392,587.33,523.25,783.99],
  wind:[349.23,523.25,698.46,880]
}
let ctx, bus, muted=false
const control=document.getElementById('volume')

function paint(){
  const silent=muted||ctx?.state!=='running'
  control.querySelector('img').src='/icons/volume-'+(silent?'x':'2')+'.svg'
  control.setAttribute('aria-label',silent?'播放声音':'关闭声音')
  control.title=(silent?'播放声音':'关闭声音')+' · M'
}
export function initSound(){
  if (ctx || !window.AudioContext) return
  ctx=new AudioContext()
  bus=ctx.createGain()
  bus.gain.value=.82
  bus.connect(ctx.destination)
  ctx.onstatechange=paint
  paint()
  // A normal browser tab may start muted. Never block the exhibit on an audio unlock.
  if(ctx.state==='suspended')ctx.resume().catch(()=>{})
}
export function toggleSound(){
  if (!ctx) return
  if(ctx.state!=='running'){muted=false;ctx.resume().catch(()=>{})}
  else muted=!muted
  bus.gain.setTargetAtTime(muted?0:.82,ctx.currentTime,.025)
  paint()
}

// Level each mono MiniMax clip once, before playback. Keep the same gain
// throughout a sentence and soften only the peaks. Effects bypass this step.
function levelVoice(buffer){
  const samples=buffer.getChannelData(0)
  let energy=0
  for(const x of samples)energy+=x*x
  const gain=Math.min(3.2,.17/Math.sqrt(energy/samples.length))
  for(let i=0;i<samples.length;i++){
    const x=samples[i]*gain
    samples[i]=Math.abs(x)<=.66?x:Math.sign(x)*(.66+.24*Math.tanh((Math.abs(x)-.66)/.24))
  }
}

async function loadVoice(text,resident,signal){
  // A network deadline must never stop an already playing line.
  const loading=AbortSignal.any([signal,AbortSignal.timeout(5000)])
  const response=await fetch('/api/speech',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({text,resident}),signal:loading})
  if(!response.ok)return null
  const buffer=await ctx.decodeAudioData(await response.arrayBuffer())
  loading.throwIfAborted()
  levelVoice(buffer)
  return buffer
}

function playVoice(buffer,signal){
  return new Promise(resolve=>{
    const source=ctx.createBufferSource()
    source.buffer=buffer
    source.connect(bus)
    function finish(ended){
      clearTimeout(watchdog)
      signal.removeEventListener('abort',stop)
      source.onended=null
      if(!ended)source.stop()
      source.disconnect()
      resolve(ended?performance.now():null)
    }
    const stop=()=>finish(false)
    source.onended=()=>finish(true)
    source.start()
    signal.addEventListener('abort',stop,{once:true})
    // Recover if the output device disappears and the audio clock stalls.
    const watchdog=setTimeout(stop,buffer.duration*1000+1500)
  })
}

// The visit owns one playing line and at most one known successor. Preparing
// a buffer never starts it. Only the scene that displays its text can do so.
export function residentVoice(resident,visitSignal){
  let pending,current
  let inFlight=Promise.resolve()
  function prepare(text){
    if(!text||pending?.text===text||visitSignal.aborted||muted)return
    pending?.controller.abort()
    const controller=new AbortController()
    const signal=AbortSignal.any([controller.signal,visitSignal])
    pending={text,controller,signal,ready:loadVoice(text,resident,signal).catch(()=>null)}
  }
  async function speak(text,next){
    prepare(text)
    if(pending?.text!==text)return null
    const clip=pending
    pending=null
    const previous=inFlight
    const task=(async()=>{
      try{
        const buffer=await clip.ready
        if(!buffer||clip.signal.aborted||muted)return null
        if(ctx.state==='suspended')await ctx.resume().catch(()=>{})
        if(ctx.state!=='running')return null
        // Start the next request while this clip is being played. The next
        // speak call still waits for this one to finish before it can start.
        prepare(next)
        await previous
        if(clip.signal.aborted||muted)return null
        current=clip
        return await playVoice(buffer,clip.signal)
      }catch{
        return null // Keep the subtitle path available even without audio output.
      }finally{
        if(current===clip)current=null
      }
    })()
    inFlight=task.catch(()=>{})
    return task
  }
  return {prepare,speak,skip:()=>current?.controller.abort()}
}

function tone(freq, delay, life, volume, end=freq, type='sine', attack=.01){
  if (!ctx || muted || ctx.state!=='running') return
  const osc=ctx.createOscillator(), gain=ctx.createGain(), t=ctx.currentTime+delay
  osc.frequency.setValueAtTime(freq,t)
  osc.frequency.exponentialRampToValueAtTime(end,t+life)
  osc.type=type
  gain.gain.setValueAtTime(.0001,t)
  gain.gain.exponentialRampToValueAtTime(volume,t+attack)
  gain.gain.exponentialRampToValueAtTime(.0001,t+life)
  osc.connect(gain).connect(bus);osc.start(t);osc.stop(t+life+.01)
}
function noise(duration,volume,hz) {
  if(!ctx||muted||ctx.state!=='running')return
  const buffer=ctx.createBuffer(1,Math.floor(ctx.sampleRate*duration),ctx.sampleRate)
  const data=buffer.getChannelData(0)
  for(let i=0;i<data.length;i++) data[i]=(Math.random()*2-1)*(1-i/data.length)**3*volume
  const src=ctx.createBufferSource(),filter=ctx.createBiquadFilter()
  filter.type='bandpass';filter.frequency.value=hz
  src.buffer=buffer;src.connect(filter).connect(bus);src.start()
}
function bell(f,d=0,v=.098){
  tone(f,d,1.7,v);tone(f*2.01,d,.62,v*.34);tone(f*3.1,d,.29,v*.12)
}
export function sound(event,key){
  if(!ctx||ctx.state!=='running'||muted) return
  switch(event){
    case 'knock':
      noise(.105,.58,910)
      tone(210,0,.23,.48,115,'sine',.002)
      tone(388,0,.14,.11,256,'triangle',.002)
      tone(1220,.042,.22,.051);break
    case 'open':
      noise(1.14,.22,430)
      motifs[key].forEach((f,i)=>bell(f,.16+i*.16,.088))
      tone(118,.07,.79,.047,320,'triangle',.1);break
    case 'choice': bell(689,0,.08);bell(920,.09,.06);break
    case 'reward':
      if(key==='brewer'){
        bell(1302);bell(1734,.028)
        for(let i=0;i<10;i++)tone(400+31*i,.16+i*.077,.117,.068,870+56*i)
      }else if(key==='gull'){
        tone(776,0,.21,.06,1600);tone(1200,.19,.33,.068,650);noise(.82,.18,1350)
      }else if(key==='taoist'){
        bell(523);bell(783,.125);tone(496,.45,.54,.1,140,'triangle')
      }else{
        noise(2.1,.26,740);motifs.wind.forEach((f,i)=>bell(f,.12*i))
      }
      break
    case 'knockback':
      // The brass knocker answers: lower, rounder, with a metallic ring.
      noise(.09,.5,620)
      tone(150,0,.3,.5,92,'sine',.002)
      tone(612,.01,.5,.05,598,'triangle',.004);tone(1290,.012,.36,.025)
      break
    case 'snatch': noise(.22,.2,2400);tone(900,0,.18,.06,1500);break
    case 'crack': noise(.5,.42,520);tone(120,.02,.4,.2,60,'triangle',.005);break
    case 'clink': bell(1760,0,.11);bell(2349,.012,.07);noise(.05,.2,4200);break
    case 'stamp': noise(.18,.51,640);tone(175,0,.24,.36,83,'sine',.004);bell(1175,.29,.074);break
    case 'page': noise(.26,.32,1830);bell(987,.15);bell(1318,.32);break
    case 'countdown': tone(760,.01,.22,.059);break
    case 'shutter':noise(.1,.4,1840);tone(232,.02,.12,.08,145,'triangle');break
  }
}
