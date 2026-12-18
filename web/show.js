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
export function actorBox(){
  const stage=$('stage').getBoundingClientRect(), box=$('actor').getBoundingClientRect(), z=zoom()
  return {x:(box.left-stage.left)/z,y:(box.top-stage.top)/z,size:box.width/z}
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
function lights(){
  // Building footprints on wind.webp at 1920 × 1200, measured from the art.
  const towers=[[10,735,55,822],[60,745,92,822],[350,790,380,835],[425,770,500,842],[555,760,600,842],[622,725,672,846],
    [690,800,750,842],[800,795,905,842],[905,765,960,846],[980,770,1010,846],[1012,710,1062,846],[1075,682,1112,850],
    [1118,655,1162,850],[1165,770,1200,850],[1205,742,1245,850],[1262,770,1300,855],[1320,805,1355,855],[1595,820,1620,860],[1633,828,1660,860]]
  const houses=[[410,840,1095,868]]
  let seed=7
  const rand=()=>(seed=(seed*16807)%2147483647)/2147483647
  const glows=[]
  for(const [x0,y0,x1,y1] of towers){
    const order=(x0-300)/1400
    for(let y=y0+6;y<y1-5;y+=7)for(let x=x0+3;x<x1-3;x+=6){
      if(rand()<.58)glows.push({x,y,w:3,h:3.6,at:order+rand()*.18,c:rand()<.82?'#ffd27a':'#fff1c4'})
    }
  }
  for(const [x0,y0,x1,y1] of houses)for(let x=x0;x<x1;x+=9)if(rand()<.6)glows.push({x,y:y0+6+rand()*16,w:4,h:4,at:(x-300)/1400+.08,c:'#ffc36a'})
  for(const x of [30,245,610,750,930]) glows.push({x,y:968,w:0,h:0,lamp:true,at:.05+x/2400})
  return glows
}
function paintSkyline(canvas,p){
  const g=canvas.getContext('2d')
  if(canvas.width!==1920){canvas.width=1920;canvas.height=1200}
  g.clearRect(0,0,1920,1200)
  if(p<=0)return
  // Dusk deepens a little so the lights read, the sculpture stays warm.
  const dim=ease(p*2.2)*.32
  const sky=g.createLinearGradient(0,0,0,900)
  sky.addColorStop(0,`rgba(38,22,88,${dim})`);sky.addColorStop(.75,`rgba(64,30,96,${dim*.7})`);sky.addColorStop(1,`rgba(64,30,96,0)`)
  g.fillStyle=sky;g.fillRect(0,0,1920,900)
  skyline??=lights()
  g.save()
  g.globalCompositeOperation='lighter'
  for(const l of skyline){
    const a=ease((p*1.25-l.at)*6)
    if(a<=0)continue
    if(l.lamp){
      const r=g.createRadialGradient(l.x,l.y,0,l.x,l.y,46)
      r.addColorStop(0,`rgba(255,214,140,${.55*a})`);r.addColorStop(1,'rgba(255,180,90,0)')
      g.fillStyle=r;g.fillRect(l.x-46,l.y-46,92,92)
      continue
    }
    g.globalAlpha=a*.95;g.fillStyle=l.c;g.fillRect(l.x,l.y,l.w,l.h)
    g.globalAlpha=a*.16;g.fillRect(l.x-2,l.y-2,l.w+4,l.h+4)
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
