import qr from './vendor/qr.js'
import { icon, seal, portraitPath } from './graphics.js'
const assets=new Map()

export function picture(path) {
  if (!assets.has(path)) {
    const img=new Image()
    img.src=path
    assets.set(path,img.decode().then(()=>img).catch(error=>{assets.delete(path);throw error}))
  }
  return assets.get(path)
}

export function saveCanvas(canvas,name) {
  const link=document.createElement('a')
  link.href=canvas.toDataURL('image/png')
  link.download=name+'.png'
  link.click()
}


const stops=['栈桥','五四广场','崂山','登州路']
const transport=['3 号线青岛站','2 / 3 / 8 号线','4 号线大河东站','2 号线利津路站']
const fields=[['where','去处','pin'],['how','怎么去','train'],['when','什么时候','cal'],['tip','小贴士','tip'],['walk','顺路走走','walk']]

function cards(person,group){
  return group.cards.filter(id=>person.cards[id]).map(id=>person.cards[id])
}

// Only authored travel text and the station receipt are allowed into the QR.
function pageText(person,group,abridged=false){
  const stamp=group.stamps[person.key]
  const guide=fields.map(([key])=>person.stamp[key])
  const facts=cards(person,group).map(c=>abridged?c.big+c.unit+' · '+c.title:c.big+c.unit+'｜'+c.title+'\n'+c.body)
  return [person.stamp.gift, ...guide,...facts,...(abridged?[]:[stamp.note,stamp.date+' '+stamp.code])].join('\n')
}

export function drawCode(canvas,text){
  const code=qr(0,'L')
  code.addData(String.fromCharCode(...new TextEncoder().encode('叩门有礼 · 青岛\n'+text)),'Byte')
  code.make()
  const n=code.getModuleCount(), pitch=6
  canvas.width=canvas.height=(n+8)*pitch
  const c=canvas.getContext('2d')
  c.fillStyle='#fff';c.fillRect(0,0,canvas.width,canvas.height)
  c.fillStyle='#11211f'
  for(let row=0;row<n;row++)for(let col=0;col<n;col++){
    if(code.isDark(row,col))c.fillRect((col+4)*pitch,(row+4)*pitch,pitch,pitch)
  }
}

const canvas='<canvas role="img" aria-label="离线文字二维码"></canvas>'
const scanButton='<button aria-label="切换二维码大小" aria-expanded="false">'+canvas+'</button>'
const notebook=document.getElementById('notebook')

export function travelPage(person,group){
  const receipt=group.stamps[person.key]
  const rows=fields.map(([key,title,image])=>
    `<div><i>${icon[image]}</i><p><b>${title}</b>${person.stamp[key]}</p></div>`).join('')
  notebook.innerHTML=`<div class="page">
      <div class="kick">青岛手账 · 第 ${group.met.length} 站</div><h2>${person.place}</h2>
      <div class="imprint">${seal(person,receipt.date)}</div>
      <p class="note">${receipt.note}<small>—— ${person.name}</small></p>
    </div><div class="page right">
      <div class="kick">${person.stamp.gift} · 游玩卡</div>
      <div class="info">${rows}</div>
      <div class="qrrow">${scanButton}<p>扫码带走这一页<small>游玩卡和三个小知识<br>纯文字 · 点码放大</small></p></div>
    </div>`
  drawCode(notebook.querySelector('canvas'),pageText(person,group))
}

function map(ring){
  const paths=['M103 470 Q199 410 302 442','M302 442 Q437 395 524 165','M524 165 Q295 37 148 236','M148 236 Q82 337 103 470']
  const pts=[[103,470,30,552],[302,442,239,524],[524,165,324,196],[148,236,39,111]]
  return `<svg class="route" viewBox="0 0 620 667" role="img" aria-label="栈桥、五四广场、崂山、登州路路线示意图">
    <defs><mask id="drawing">
      ${paths.map(d=>`<path class="trace" d="${d}" fill="none" stroke="white" stroke-width="10" pathLength="1" stroke-dasharray="1"/>`).join('')}
    </mask></defs>
    <path d="M0 488 Q196 481 306 460 T620 262 V667 H0Z" fill="#bce0de"/>
    <path d="M0 488 Q196 481 306 460 T620 262" fill="none" stroke="#558d85" stroke-width="4"/>
    <path d="M427 154 L488 51 L534 105 L557 71 L608 150 M436 543 q19 -10 38 0 t38 0 M467 409 q19 -10 38 0 t38 0 M47 623 q19 -10 38 0 t38 0" stroke-linecap="round" fill="none" stroke="#578e87" stroke-width="4"/>
    <text x="276" y="625" font-size="28" fill="#427e79" letter-spacing="16">黄 海</text>
    <path d="${paths.join(' ')}" fill="none" stroke="#be392b" stroke-width="5" stroke-dasharray="13 11" mask="url(#drawing)"/>
    ${pts.map(([x,y,tx,ty],i)=>`<circle cx="${x}" cy="${y}" r="46" stroke="#be392b" stroke-width="4" fill="#fff9eb"/>
      <image href="${portraitPath(ring[i])}" x="${x-47}" y="${y-47}" width="94" height="94"/>
      <g transform="translate(${tx} ${ty})" stroke="#fcf6e7" stroke-width="7" paint-order="stroke" fill="#193e39">
        <text font-family="Noto Serif SC,serif" font-weight="900" font-size="30">${'①②③④'[i]} ${stops[i]}</text>
        <text y="32" font-size="21">${transport[i]}</text>
      </g>`).join('')}
    </svg>`
}

export function finale({ring,script},group,speed){
  const stamps=ring.map((key,i)=>`<div><div class="imprint">${seal(script[key],group.stamps[key]?.date||'')}</div>${'①②③④'[i]} ${stops[i]}</div>`).join('')
  const friends=ring.map(k=>`<img class="friend" alt="" src="${portraitPath(k)}">`).join('')
  notebook.innerHTML=`<div class="page"><div class="kick">我的青岛手账 · 路线示意</div>
      <h2>四个章，一条路线</h2>${map(ring)}</div>
    <div class="page right"><div class="stamps">${stamps}</div>
      <div class="qrrow">${scanButton}<p>扫码带走四站路线<small>12 个知识点 · 4 张游玩卡<br>崂山建议单独留一天<br>点码放大</small></p></div>
    </div>${friends}`
  for(const [i,el] of notebook.querySelectorAll('.friend').entries()){
    el.style.left=[-110,1590,1590,-110][i]+'px'
    el.style.bottom=[350,382,90,69][i]+'px'
    el.style.height=[327,246,268,303][i]+'px'
  }
  for(const [i,el] of notebook.querySelectorAll('.trace').entries())el.style.animationDelay=(.6+i*.86)/speed+'s'
  for(const [i,el] of notebook.querySelectorAll('.imprint').entries())el.style.animationDelay=(.86+i*.86)/speed+'s'
  drawCode(notebook.querySelector('canvas'),ring.map(k=>pageText(script[k],group,true)).join('\n\n'))
}

export function collection({script,ring},group){
  const box=document.getElementById('collection')
  box.innerHTML=ring.filter(k=>group.stamps[k]||cards(script[k],group).length).map(k=>{
    const person=script[k],stamp=group.stamps[k]
    return `<section data-key="${k}"><h3>${person.place}</h3>
      ${stamp?`<p>${stamp.note}</p>${canvas}`:''}
      ${cards(person,group).map(c=>`<details><summary>${c.title}</summary><img src="${c.art}" alt=""><p>${c.body}</p></details>`).join('')}</section>`
  }).join('')
  if(!box.childElementCount)box.textContent='敲两下门，来收第一张知识卡吧。'
  for(const img of box.querySelectorAll('img'))img.addEventListener('error',()=>img.remove(),{once:true})
  for(const el of box.querySelectorAll('canvas'))drawCode(el,pageText(script[el.parentElement.dataset.key],group))
}
