// Low-overdraw foreground effects, drawn in stage pixels (1920 × 1200) so they line up
// with the scene at any window size. The camera and characters live in actor.js.
import { actorBox } from './show.js'
const {PI,sin,cos}=Math, tau=2*PI
const W=1920,H=1200,TOP=150
const clamp = t => Math.max(0,Math.min(1,t))
const ease = t => (t=clamp(t), t*t*(3-2*t))
const seeds = Array.from({length:60},(_,i)=>({
  x: (i*.618033989)%1, y: (i*.405775+.351)%1, speed:.4+(i*17%19)*.046,
  a: (i*1.1851)%tau, n:i,
}))
function star(c,x,y,r,color){
  c.beginPath();c.moveTo(x,y-r)
  c.quadraticCurveTo(x,y,x+r*.7,y);c.quadraticCurveTo(x,y,x,y+r)
  c.quadraticCurveTo(x,y,x-r*.7,y);c.quadraticCurveTo(x,y,x,y-r)
  c.fillStyle=color;c.fill()
}

function drift(c,k,t){
  const u=H
  for(const p of seeds){
    const life=(p.y+t*p.speed*.078)%1
    const y=H*(k==='gull'||k==='taoist'?life:1-life)
    const x=(p.x*W+u*.045*sin(t*p.speed+p.a)+W+t*p.speed*u*.016)%W
    const size=u*(.0022+p.speed*.003)
    c.globalAlpha=(k==='door'?.53:.73)*sin(life*PI)*(.5+.48*sin(p.a+t*2))
    if((k==='taoist'||k==='gull')&&p.n%3===0){
      c.fillStyle=k==='taoist'?'#ffb6a0':'#ffc6d2'
      c.beginPath()
      c.ellipse(x,y,1.8*size,size*(.6+.4*sin(3*t+p.a)),p.a+sin(t),0,tau);c.fill()
    } else if (k==='wind'||p.n%6===0) star(c,x,y,size*1.45,'#fff6b5')
    else {c.fillStyle='#fff3b9';c.beginPath();c.arc(x,y,size*.53,0,tau);c.fill()}
  }
  c.globalAlpha=1
}

// Golden bubbles from the two bottles' clink, kept below the top navigation.
function bubbles(c,t,origin){
  const u=900
  for (const p of seeds.slice(0,46)){
    const life=clamp((t-1-p.y*.9)*p.speed*.55)
    if(life<=0||life>=1)continue
    const x=origin.x+sin(p.a)*u*life*.42+.03*u*sin(8*life+p.a)
    const y=origin.y-u*(1.1*life-.3*life*life)*(.55+p.speed*.44)
    if(y<TOP+30)continue
    const s=u*(.008+p.y*.03)*Math.sqrt(life)
    c.globalAlpha=sin(life*PI)**.55
    const fill=c.createRadialGradient(x-s*.2,y-s*.2,0,x,y,s)
    fill.addColorStop(0,'#fff1a125');fill.addColorStop(.78,'#ffb53291');fill.addColorStop(1,'#ffdc80')
    c.beginPath();c.arc(x,y,s,0,tau);c.fillStyle=fill;c.fill()
    c.strokeStyle='#fffde2';c.lineWidth=2
    c.beginPath();c.arc(x,y,s*.75,3.48,4.92);c.stroke()
  }
  c.globalAlpha=1
}

// Plaster dust when the cloud wall splits.
function dust(c,t,box){
  const p=clamp((t-1.1)/1.1)
  if(!p||p===1)return
  const cx=box.x+box.size/2, base=box.y+box.size*.87
  for(const s of seeds.slice(0,36)){
    const side=s.n%2?1:-1
    const x=cx+side*(80+s.x*260*ease(p))+side*40*sin(s.a)
    const y=base-60-s.y*560+p*p*120*s.speed
    const r=8+s.speed*26*(.4+p)
    c.globalAlpha=.45*sin(PI*p)*(.4+.6*s.y)
    c.fillStyle=s.n%3?'#efe6d4':'#d9cdb6'
    c.beginPath();c.arc(x,y,r,0,tau);c.fill()
  }
  c.globalAlpha=1
}

function enchant(c,t,box){
  const p=clamp(t/2.65)
  if(p===1)return
  const x=box.x+box.size/2,y=box.y+box.size*.55
  c.save();c.translate(x,y)
  c.globalAlpha=ease(p*5)*ease((1-p)*4)
  const r=H*ease(p*3.8)*.2
  c.shadowBlur=26;c.shadowColor='#ff9e21'
  c.lineWidth=4;c.strokeStyle='#ffef8e'
  for (const size of [r,r*.9]){c.beginPath();c.arc(0,0,size,0,tau);c.stroke()}
  c.rotate(p*2.25)
  for(let i=0;i<36;i++){
    c.rotate(tau/36)
    if(i%3===0)star(c,r*1.08,0,.059*r,'#fff4c3')
    else{c.fillStyle='#fff5b2';c.fillRect(r*.93,-1,r*.043,2)}
  }
  c.restore()
}

function sparks(c,t,cx,cy,spread=1){
  for (const part of seeds){
    const p=clamp(t*.56*part.speed)
    if(!p||p===1)continue
    const r=H*(.12+.45*part.y)*p**.66*spread
    const y=cy+r*sin(part.a)+H*(p*p-.65*p)*.6
    if(y<TOP)continue
    c.globalAlpha=sin(PI*p)
    star(c,cx+r*cos(part.a),y,(4+H*.008)*part.speed,part.n%2?'#ffda62':'#fff7d5')
  }
  c.globalAlpha=1
}

export function ambience(canvas){
  const c=canvas.getContext('2d')
  const reduce=matchMedia('(prefers-reduced-motion: reduce)')
  let speed=1,phase='door', key='door', born=performance.now(), last=0, scale=0
  function resize(){
    const zoom=(document.getElementById('stage').getBoundingClientRect().width/W)||1
    scale=Math.min(1.4,devicePixelRatio)*zoom
    canvas.width=Math.round(W*scale);canvas.height=Math.round(H*scale)
  }
  addEventListener('resize',()=>requestAnimationFrame(resize));resize();requestAnimationFrame(resize)
  function draw(now){
    requestAnimationFrame(draw)
    if(document.hidden || reduce.matches || now-last<31) return
    last=now
    c.setTransform(1,0,0,1,0,0)
    c.clearRect(0,0,canvas.width,canvas.height)
    if(['pose','postcard','countdown','stamp','finale','paused'].includes(phase))return
    c.setTransform(scale,0,0,scale,0,0)
    const t=(now-born)/1000*speed
    drift(c,key,now/1000)
    if(phase==='reward'){
      const box=actorBox()
      if(key==='brewer')bubbles(c,t,{x:box.x+box.size*.2,y:box.y+box.size*.34})
      else if(key==='taoist')dust(c,t,box)
      else if(key==='wind')sparks(c,t-.3,box.x+box.size/2,box.y+box.size*.45,.8)
    }else if(phase==='encore'&&key==='taoist'){
      enchant(c,t,actorBox())
    }else if(phase==='encore'&&key==='brewer'){
      const box=actorBox();bubbles(c,t+1.6,{x:box.x+box.size*.2,y:box.y+box.size*.34})
    }
  }
  requestAnimationFrame(draw)
  reduce.addEventListener('change',()=>c.clearRect(0,0,canvas.width,canvas.height))
  return (name,person,rate=1)=>{
    if(name!==phase||person?.key!==key)born=performance.now()
    phase=name;key=person?.key||'door'
    speed=rate
  }
}
