// Low-overdraw foreground effects, in screen pixels. The camera and characters live in actor.js.
const {PI,sin,cos,pow}=Math, tau=2*PI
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

function drift(c,w,h,k,t,u){
  for(const p of seeds){
    const life=(p.y+t*p.speed*.078)%1
    const y=h*(k==='gull'||k==='taoist'?life:1-life)
    const x=(p.x*w+u*.045*sin(t*p.speed+p.a)+w+t*p.speed*u*.016)%w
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

function bubbles(c,w,h,t,u) {
  for (const p of seeds.slice(0,43)){
    const life=clamp((t-p.y*.7)*p.speed*.62)
    if(life<=0||life>=1)continue
    const x=w/2+sin(p.a)*u*life*.96+.037*u*sin(8*life+p.a)
    const y=h*.6-u*(1.64*life-.81*life*life)*(.55+p.speed*.44)
    const s=u*(.01+p.y*.043)*Math.sqrt(life)
    c.globalAlpha=sin(life*PI)**.55
    const fill=c.createRadialGradient(x-s*.2,y-s*.2,0,x,y,s)
    fill.addColorStop(0,'#fff1a125');fill.addColorStop(.78,'#ffb53291');fill.addColorStop(1,'#ffdc80')
    c.beginPath();c.arc(x,y,s,0,tau);c.fillStyle=fill;c.fill()
    c.strokeStyle='#fffde2';c.lineWidth=Math.max(1,u*.0025)
    c.beginPath();c.arc(x,y,s*.75,3.48,4.92);c.stroke()
  }
  c.globalAlpha=1
}

function pastry(c,w,h,t,u){
  const p=clamp((t-.32)/1.41)
  if(!p||p===1)return
  c.save()
  c.translate(w*.5+u*(.12+.24*sin(PI*p)),h*.59-u*(.32*sin(PI*p)-.33*p**4))
  c.rotate(-.6+1.58*p)
  const s=u*(.27+p**3*1.66)
  c.scale(s,s);c.globalAlpha=ease(p*4)*ease((1-p)*4)
  c.shadowColor='#78361383';c.shadowBlur=10
  for(const a of [-.053,.053]){
    const g=c.createLinearGradient(a-.064,0,a+.064,0)
    g.addColorStop(0,'#c66017');g.addColorStop(.33,'#ffda74');g.addColorStop(.68,'#ee9426');g.addColorStop(1,'#aa4d0d')
    c.fillStyle=g;c.beginPath();c.roundRect(a-.064,-.26,.128,.52,.064);c.fill()
    c.shadowBlur=0
    for(const pt of seeds){
      c.fillStyle=pt.n%2?'#ffedabbb':'#c06a2388'
      c.beginPath();c.arc(a-.04+.08*pt.x,pt.y*.45-.22,.002+pt.speed*.002,0,tau);c.fill()
    }
  }
  c.restore()
}

function enchant(c,w,h,t,u,finale){
  const p=clamp(t/2.65)
  if(p===1)return
  const x=w/2-(finale?0:u*.275),y=h*.48
  c.save();c.translate(x,y)
  c.globalAlpha=ease(p*5)*ease((1-p)*4)
  const r=u*ease(p*3.8)*(finale?.34:.17)
  c.shadowBlur=u*.022;c.shadowColor='#ff9e21'
  c.lineWidth=Math.max(1,u*.004);c.strokeStyle='#ffef8e'
  for (const size of [r,r*.9]){
    c.beginPath();c.arc(0,0,size,0,tau);c.stroke()
  }
  c.save();c.rotate(p*2.25);c.fillStyle='#fff5b2'
  for(let i=0;i<36;i++){
    c.rotate(tau/36)
    if(i%3===0)star(c,r*1.08,0,.059*r,'#fff4c3')
    else c.fillRect(r*.93,-1,r*.043,2)
  }
  c.restore()
  if(!finale && p>.23 && document.getElementById('actor').dataset.render!=='3d'){
    const f=clamp((p-.23)*1.49)
    c.translate(f*.24*u, u*(-.61*f+1.25*f*f))
    c.scale(-u*.0016*ease(6*f),u*.0016*ease(6*f));c.rotate(-.32+2*f)
    c.shadowBlur=6;c.shadowColor='#55210880'
    c.beginPath();c.moveTo(-51,0);c.lineTo(-85,-29);c.lineTo(-80,26);c.closePath();c.fillStyle='#f8782b';c.fill()
    c.fillStyle='#ffa330';c.beginPath();c.ellipse(0,0,59,34,0,0,tau);c.fill()
    c.beginPath();c.ellipse(-12,14,34,14,0,0,tau);c.fillStyle='#ffdd87';c.fill()
    c.beginPath();c.arc(30,-7,13,0,tau);c.fillStyle='#fffeea';c.fill()
    c.beginPath();c.arc(33,-7,7,0,tau);c.fillStyle='#143235';c.fill()
    c.beginPath();c.ellipse(-14,-1,14,8,.32,0,tau);c.fillStyle='#f5692c';c.fill()
  }
  c.restore()
}

function ribbons(c,w,h,t,u) {
  c.save()
  const p=clamp(t/3)
  c.globalAlpha=ease(p*5)*ease((1-p)*4)
  for (const direction of [1,-1]) {
    const width=u*.039
    const x=i=>w/2+direction*u*(.194+i*.86+.035*cos(t*3+4*i))
    const y=i=>h*.70+u*(-i*.37+.073*sin(t*4-i*8+direction))
    const spread=i=>width*(1-i)*(.68+.37*sin(t*3+5*i))
    const end=ease(p*2)
    c.fillStyle=direction>0?'#ee3326':'#ff8456'
    for(const reverse of [false,true]){
      c.beginPath()
      for(let n=0;n<=100;n++){
        const i=n*end*.01
        c.lineTo(x(i),y(i)+(reverse?spread(i):0))
      }
      if(reverse){c.strokeStyle='#ffce85';c.lineWidth=2;c.stroke()}
      else{
        for(let n=100;n>=0;n--){
          const i=n*end*.01
          c.lineTo(x(i),y(i)+spread(i))
        }
        c.fill()
      }
    }
  }
  c.restore()
}

function sparks(c,w,h,t,u) {
  for (const part of seeds){
    const p=clamp(t*.56*part.speed)
    if(!p||p===1)continue
    const r=u*(.23+.71*part.y)*p**.66
    c.globalAlpha=sin(PI*p)
    star(c,w/2+r*cos(part.a),h*.5+r*sin(part.a)+u*(p*p-.65*p),
      (3+u*.008)*part.speed, part.n%2?'#ffda62':'#fff7d5')
  }
  c.globalAlpha=1
}

export function ambience(canvas){
  const c=canvas.getContext('2d')
  const reduce=matchMedia('(prefers-reduced-motion: reduce)')
  let speed=1,phase='door', key='door', born=performance.now(), last=0, width,height,unit
  function resize(){
    const ratio=Math.min(1.4,devicePixelRatio)
    width=innerWidth;height=innerHeight;unit=Math.min(width,height)
    canvas.width=width*ratio;canvas.height=height*ratio;c.scale(ratio,ratio)
  }
  addEventListener('resize',resize);resize()
  function draw(now){
    requestAnimationFrame(draw)
    if(document.hidden || reduce.matches || now-last<31) return
    last=now
    c.clearRect(0,0,width,height)
    if(['pose','postcard','countdown','stamp','finale','paused'].includes(phase))return
    const t=(now-born)/1000*speed
    drift(c,width,height,key,now/1000,unit)
    if(phase==='reward'||phase==='encore') {
      const x=({gull:657,wind:862,taoist:697,brewer:728})[key]
      c.save()
      c.translate((x/1920-.5)*width,0)
    }
    if(phase==='reward') {
      if(key!=='gull'||document.getElementById('actor').dataset.render!=='3d'){
        const effect={brewer:bubbles,gull:pastry,taoist:enchant,wind:ribbons}[key]
        effect?.(c,width,height,t,unit)
      }
      if(key!=='taoist')sparks(c,width,height,t,unit)
    }else if(phase==='encore'&&key==='taoist') enchant(c,width,height,t,unit,true)
    if(phase==='reward'||phase==='encore')c.restore()

  }
  requestAnimationFrame(draw)
  reduce.addEventListener('change',()=>c.clearRect(0,0,width,height))
  return (name,person,rate=1)=>{
    phase=name;key=person?.key||'door'
    born=performance.now();speed=rate
  }
}
