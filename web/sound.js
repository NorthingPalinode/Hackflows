// Pre-recorded dialogue is cached. Live replies stay only for the current performance.
const motifs = {
  brewer:[293.66,369.99,440,587.33],
  gull:[659.25,880,783.99,987.77],
  taoist:[392,587.33,523.25,783.99],
  wind:[349.23,523.25,698.46,880]
}
const voices=new Map()
let ctx, bus, source, muted=false, voiceSerial=0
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
    case 'gift': motifs[key].slice().reverse().forEach((f,i)=>bell(f,i*.124,.08));break
    case 'ticket': noise(.26,.32,1830);bell(987,.15);bell(1318,.32);break
    case 'countdown': tone(760,.01,.22,.059);break
    case 'shutter':noise(.1,.4,1840);tone(232,.02,.12,.08,145,'triangle');break
  }
}

let approved=new Set()
export function setCast(speech){
  approved=new Set(speech?.model==='eleven_v4'?speech.clips:[])
}
function recording(key,field){
  if(!ctx) return Promise.reject(new Error('No audio device'))
  const id=key+'-'+field
  if(!approved.has(id))return Promise.resolve(null)
  if(!voices.has(id)) voices.set(id,fetch('/voices/'+id+'.wav').then(res=>{
    if(!res.ok)throw new Error('Missing local line')
    return res.arrayBuffer()
  }).then(buf=>ctx.decodeAudioData(buf)).catch(e=>{voices.delete(id);throw e}))
  return voices.get(id)
}

export function prime(key){
  for(const name of ['hello','action','invite','goodbye','reward','encore'])
    recording(key,name).catch(()=>{})
}

export function stopVoice(){
  ++voiceSerial
  if(source){source.stop();source.disconnect();source=null}
}
export async function say(key,field,line,canPlay=true){
  stopVoice()
  const token=voiceSerial
  let ms=Math.max(2450,line.length*198)
  try {
    const sourceClip=recording(key,field)
    const clip=await Promise.race([sourceClip,new Promise(resolve=>setTimeout(resolve,1800))])
    if(!clip || token!==voiceSerial) return ms
    ms=Math.max(ms,clip.duration*1000+270)
    if(canPlay && ctx.state==='running' && !muted){
      source=ctx.createBufferSource()
      source.buffer=clip
      source.connect(bus)
      const playing=source
      playing.onended=()=>{
        playing.disconnect()
        if(source===playing)source=null
      }
      source.start()
    }
  } catch { /* The same cue remains readable in subtitles. */ }
  return ms
}
