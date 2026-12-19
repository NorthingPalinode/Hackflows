// Stage choreography that lives outside the 3D canvas: the gull's flight path, the
// skyline lighting up, the cloud wall, the clink, and the door knocking back.
// All coordinates are stage pixels (1920 × 1200); the stage itself is zoomed to fit.
const $=id=>document.getElementById(id)
const clamp=t=>Math.max(0,Math.min(1,t))
const ease=t=>(t=clamp(t),t*t*(3-2*t))
const reduced=()=>matchMedia('(prefers-reduced-motion: reduce)').matches

export function zoom(){
  return $('stage').getBoundingClientRect().width/1920||1
}
// Where the resident's face is, as a fraction of the square actor box (rest pose).
const HEAD={gull:[.485,.36],wind:[.5,.47],taoist:[.5,.31],brewer:[.505,.5]}
const BEAK=[.482,.385]
// Read the layout the actor is heading to (CSS variables), not its mid-transition box:
// a reward starts while the actor is still easing out of the compact gesture layout.
export function actorBox(){
  const css=getComputedStyle($('stage')), n=name=>parseFloat(css.getPropertyValue(name))
  const x=n('--x'), floor=n('--floor'), size=n('--size')
  if(!Number.isFinite(x+floor+size)){
    const stage=$('stage').getBoundingClientRect(), box=$('actor').getBoundingClientRect(), z=zoom()
    return {x:(box.left-stage.left)/z,y:(box.top-stage.top)/z,size:box.width/z}
  }
  return {x:x-size/2,y:floor-size*.8698,size}
}
export function headPoint(key){
  const b=actorBox(), [fx,fy]=HEAD[key]||[.5,.4]
  return {x:b.x+b.size*fx,y:b.y+b.size*fy}
}

// Point the speech bubble's tail at the resident's face.
export function aimTail(key){
  const bubble=$('dialogue')
  if(bubble.hidden||$('actor').hidden||!key)return
  const stage=$('stage').getBoundingClientRect(), z=zoom(), r=bubble.getBoundingClientRect()
  const left=(r.left-stage.left)/z, width=r.width/z, top=(r.top-stage.top)/z, height=r.height/z
  const head=headPoint(key)
  const below=head.y>top+height*.5
  const x=Math.max(44,Math.min(width-110,head.x-left-30))
  bubble.style.setProperty('--tail',x+'px')
  // Lean the tip toward the face; mirrored when the face is right of the tail.
  const toward=head.x<left+x+34?'left':'right'
  bubble.dataset.tail=below?toward:'side'
  if(!below){
    bubble.style.setProperty('--tail-y',Math.max(40,Math.min(height-80,head.y-top-20))+'px')
    bubble.dataset.tail=head.x<left?'west':'east'
  }
}

// ---------- Rewards ----------

let skyline=null
// Building footprints on wind.webp at 1920 × 1200 (x0, top, x1, waterline), measured from the art.
const TOWERS=[[10,735,55,822],[62,750,85,822],[375,788,420,838],[425,770,500,838],[555,762,600,840],[622,725,672,845],
  [680,795,718,845],[800,795,905,842],[912,763,958,845],[980,770,1010,845],[1012,710,1062,850],[1074,682,1112,850],
  [1118,654,1162,850],[1165,768,1205,850],[1208,742,1245,850],[1262,768,1300,850],[1320,805,1355,855],[1595,820,1620,860],[1633,828,1660,860]]
function lights(){
  let seed=7
  const rand=()=>(seed=(seed*16807)%2147483647)/2147483647
  const glows=[], towers=[]
  for(const [x0,y0,x1,y1] of TOWERS){
    // The city lights up building by building, sweeping from the sculpture toward the sun.
    const at=Math.max(0,(x0-300)/1500)+rand()*.05
    towers.push({x0,y0,x1,y1,at})
    for(let y=y0+6;y<y1-5;y+=7)for(let x=x0+3;x<x1-3;x+=6){
      if(rand()<.42)glows.push({x,y,w:2.6,h:3.4,at:at+rand()*.08,c:rand()<.8?'#ffcf7a':'#fff0c2'})
    }
  }
  for(const [x0,y0,x1,y1] of [[410,840,650,866],[690,842,1095,868]])
    for(let x=x0;x<x1;x+=8)if(rand()<.65)glows.push({x,y:y0+5+rand()*14,w:4,h:4,at:(x-300)/1500+.06,c:'#ffc36a'})
  const lamps=[30,245,610,750,930,1180,1420,1660].map(x=>({x,y:x<980?968:1000,at:.02+x/2600}))
  return {glows,towers,lamps}
}
function paintSkyline(canvas,p){
  const g=canvas.getContext('2d')
  if(canvas.width!==1920){canvas.width=1920;canvas.height=1200}
  g.clearRect(0,0,1920,1200)
  if(p<=0)return
  // Dusk deepens first so the lights read; the sculpture keeps its warm red.
  const dim=ease(p*2.4)
  const sky=g.createLinearGradient(0,0,0,1200)
  sky.addColorStop(0,`rgba(30,18,78,${.5*dim})`);sky.addColorStop(.62,`rgba(52,26,92,${.38*dim})`);sky.addColorStop(.75,`rgba(40,22,80,${.3*dim})`);sky.addColorStop(1,`rgba(20,12,40,${.22*dim})`)
  g.fillStyle=sky;g.fillRect(0,0,1920,1200)
  skyline??=lights()
  const lit=at=>ease((p*1.4-.1-at)*5)
  g.save()
  g.globalCompositeOperation='lighter'
  for(const t of skyline.towers){
    const a=lit(t.at)
    if(a<=0)continue
    // A warm wash on the facade, and its reflection trembling on the bay.
    const wash=g.createLinearGradient(0,t.y0,0,t.y1)
    wash.addColorStop(0,`rgba(255,150,80,${.06*a})`);wash.addColorStop(1,`rgba(255,190,110,${.2*a})`)
    g.fillStyle=wash;g.fillRect(t.x0,t.y0,t.x1-t.x0,t.y1-t.y0)
    const r=g.createLinearGradient(0,t.y1+18,0,t.y1+118)
    r.addColorStop(0,`rgba(255,196,110,${.34*a})`);r.addColorStop(1,'rgba(255,196,110,0)')
    g.fillStyle=r
    for(let y=t.y1+18;y<t.y1+118;y+=5)g.fillRect(t.x0+2+Math.sin(y*.7)*3,y,t.x1-t.x0-4,2.4)
  }
  for(const l of skyline.glows){
    const a=lit(l.at)
    if(a<=0)continue
    g.globalAlpha=a*.72;g.fillStyle=l.c;g.fillRect(l.x,l.y,l.w,l.h)
    g.globalAlpha=a*.14;g.fillRect(l.x-2,l.y-2,l.w+4,l.h+4)
  }
  g.globalAlpha=1
  for(const l of skyline.lamps){
    const a=lit(l.at)
    if(a<=0)continue
    const r=g.createRadialGradient(l.x,l.y,0,l.x,l.y,70)
    r.addColorStop(0,`rgba(255,220,150,${.7*a})`);r.addColorStop(1,'rgba(255,180,90,0)')
    g.fillStyle=r;g.fillRect(l.x-70,l.y-70,140,140)
  }
  g.restore()
  g.globalAlpha=1
}

function palmSvg(){
  return `<defs><radialGradient id="palmGlow"><stop offset="0" stop-color="#fff7d6" stop-opacity=".95"/><stop offset="1" stop-color="#ffe7a8" stop-opacity="0"/></radialGradient>
    <linearGradient id="dough" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#ffd270"/><stop offset=".5" stop-color="#f0a234"/><stop offset="1" stop-color="#b8661b"/></linearGradient></defs>
    <ellipse cx="0" cy="-10" rx="110" ry="120" fill="url(#palmGlow)"/>
    <path d="M-62 92 C-84 40 -92 -6 -80 -22 C-70 -34 -56 -26 -52 -8 L-48 8 L-48 -84 C-48 -102 -22 -102 -22 -84 L-22 -20 L-22 -104 C-22 -122 6 -122 6 -104 L6 -20 L6 -96 C6 -114 34 -114 34 -96 L34 -14 L34 -70 C34 -86 60 -86 60 -70 L60 26 C60 72 34 100 -6 100 C-34 100 -52 90 -62 92Z"
      fill="#fffaf0" fill-opacity=".42" stroke="#fffdf4" stroke-width="5" stroke-linejoin="round"/>
    <g id="snack" transform="translate(4 -6) rotate(-14)">
      <rect x="-82" y="-17" width="164" height="18" rx="9" fill="url(#dough)" stroke="#8d4a12" stroke-width="2"/>
      <rect x="-78" y="-2" width="158" height="18" rx="9" fill="url(#dough)" stroke="#8d4a12" stroke-width="2"/>
      <path d="M-66 -9 H62 M-62 7 H66" stroke="#ffe8a8" stroke-width="2.6" stroke-dasharray="7 9" stroke-linecap="round"/>
    </g>`
}

function animate(el,frames,ms,options={}){
  return el.animate(frames,{duration:ms,easing:'linear',fill:'forwards',...options})
}

// Returns a handle; stop() reverts every element it touched.
export function reward(key,{speed=1,target=null,lit=null,play=()=>{}}={}){
  const anims=[], timers=[], cleanup=[]
  const ms=t=>t*1000/speed
  const later=(t,fn)=>timers.push(setTimeout(fn,ms(t)))
  const still=reduced()
  if(key==='gull'&&!still&&$('actor').dataset.render==='3d'){
    const box=actorBox()
    // The visitor's palm: mapped from hand keypoints when the sensor gives them, else centre-right.
    const goal=target||{x:1210,y:700}
    goal.x=Math.max(980,Math.min(1700,goal.x));goal.y=Math.max(380,Math.min(930,goal.y))
    const beak={x:box.x+box.size*BEAK[0],y:box.y+box.size*BEAK[1]}
    const dx=goal.x-beak.x, dy=goal.y-beak.y+18
    const palm=$('palm')
    palm.querySelector('svg').innerHTML=palmSvg()
    palm.style.left=goal.x+'px';palm.style.top=goal.y+'px'
    palm.hidden=false
    anims.push(animate(palm,[{opacity:0,scale:.7},{opacity:1,scale:1,offset:.1},{opacity:1,scale:1,offset:.82},{opacity:0,scale:.95}],ms(2.6)))
    const snack=palm.querySelector('#snack')
    anims.push(animate(snack,[{opacity:1},{opacity:1,offset:.98},{opacity:0}],ms(1.66)))
    const actor=$('actor')
    anims.push(animate(actor,[
      {translate:'0 0',rotate:'0deg',scale:'1'},
      {translate:'-30px 26px',rotate:'0deg',scale:'1',offset:.06},
      {translate:'-120px -980px',rotate:'-14deg',scale:'.9',offset:.2},
      {translate:`${dx+420}px ${dy-760}px`,rotate:'24deg',scale:'.82',offset:.3},
      {translate:`${dx+90}px ${dy-150}px`,rotate:'30deg',scale:'.92',offset:.43},
      {translate:`${dx}px ${dy}px`,rotate:'12deg',scale:'.95',offset:.5},
      {translate:`${dx-170}px ${dy-330}px`,rotate:'-18deg',scale:'.9',offset:.62},
      {translate:`${dx*.35}px -420px`,rotate:'-22deg',scale:'.95',offset:.78},
      {translate:'0 -30px',rotate:'-4deg',scale:'1',offset:.9},
      {translate:'0 0',rotate:'0deg',scale:'1'}
    ],ms(3.4),{easing:'ease-in-out'}))
    later(1.68,()=>play('snatch'))
    cleanup.push(()=>{palm.hidden=true})
  }
  if(key==='wind'){
    const canvas=$('skyline')
    if(lit){
      const img=$('litLand');img.src=lit;img.hidden=false
      anims.push(animate(img,[{opacity:0},{opacity:0,offset:.15},{opacity:1}],ms(still?.01:2.6),{easing:'ease-in'}))
      cleanup.push(()=>{img.hidden=true;img.removeAttribute('src')})
    }else{
      let raf, start=performance.now()
      const run=now=>{
        const p=still?1:clamp((now-start)*speed/3200)
        paintSkyline(canvas,p)
        if(p<1)raf=requestAnimationFrame(run)
      }
      raf=requestAnimationFrame(run)
      cleanup.push(()=>{cancelAnimationFrame(raf);paintSkyline(canvas,0)})
    }
  }
  if(key==='taoist'){
    const wall=$('cloudWall')
    wall.hidden=false
    wall.classList.remove('split');void wall.offsetWidth
    wall.classList.add('rise')
    later(still?0:1.15,()=>{wall.classList.add('split');play('crack')})
    later(still?0:1.95,()=>{wall.hidden=true;wall.classList.remove('rise','split')})
    cleanup.push(()=>{wall.hidden=true;wall.classList.remove('rise','split')})
  }
  if(key==='brewer'){
    const ding=$('ding'), box=actorBox()
    ding.style.left=box.x+box.size*.18+'px';ding.style.top=box.y+box.size*.33+'px'
    later(still?0:.98,()=>{ding.hidden=false;ding.classList.remove('pop');void ding.offsetWidth;ding.classList.add('pop');play('clink')})
    later(still?.01:2.2,()=>{ding.hidden=true})
    cleanup.push(()=>{ding.hidden=true})
  }
  return {stop(){
    for(const t of timers)clearTimeout(t)
    for(const a of anims)a.cancel()
    for(const c of cleanup)c()
  }}
}

// Keep the skyline lit through the encore, then let it fade.
export function dimSkyline(){
  const canvas=$('skyline')
  if(!canvas.width||canvas.width===1)return
  const start=performance.now()
  const run=now=>{
    const p=1-clamp((now-start)/900)
    paintSkyline(canvas,p)
    if(p>0)requestAnimationFrame(run)
  }
  requestAnimationFrame(run)
}

// ---------- The door knocks back ----------
// The visitors knocked twice; the knocker answers with the same rhythm, light flickers
// in the door gap and a silhouette leans out of its window before the door opens.
export function knockBack({gap=.42,speed=1,resident,play=()=>{}}={}){
  const ms=t=>t*1000/speed
  const knocker=$('knocker'), slit=$('slit')
  const pane=document.querySelector(`.pane[data-window="${resident}"]`)
  pane?.classList.add('peek')
  const timers=[]
  const strike=at=>timers.push(setTimeout(()=>{
    play('knockback')
    knocker.classList.remove('strike');slit.classList.remove('flash');void knocker.offsetWidth
    knocker.classList.add('strike');slit.classList.add('flash')
  },ms(at)))
  const first=.42, second=first+Math.max(.26,Math.min(.75,gap))
  if(!reduced()){strike(first);strike(second)}else play('knockback')
  const total=reduced()?.2:second+.95
  return new Promise(done=>timers.push(setTimeout(()=>{
    knocker.classList.remove('strike');slit.classList.remove('flash')
    done()
  },ms(total)))).finally(()=>{pane?.classList.remove('peek')})
}
