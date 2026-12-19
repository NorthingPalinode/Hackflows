import qr from './vendor/qr.js'
import { icon, seal, portraitPath, plate } from './graphics.js'
import { wrap, curly } from './text.js'
const assets=new Map()

export function picture(path) {
  if (!assets.has(path)) {
    const img=new Image()
    img.src=path
    assets.set(path,img.decode().then(()=>img).catch(error=>{assets.delete(path);throw error}))
  }
  return assets.get(path)
}

// Real places only: the notebook, stamp and QR never print a resident's made-up home.
const STOPS={gull:'栈桥',wind:'五四广场',taoist:'崂山',brewer:'登州路'}
const METRO={gull:'3 号线青岛站',wind:'2/3/8 号线五四广场站',taoist:'4 号线大河东站',brewer:'2 号线利津路站'}
// [lon, lat] of each stop, for the coastline fallback map.
const GEO={gull:[120.318,36.062],wind:[120.384,36.061],taoist:[120.628,36.163],brewer:[120.343,36.084]}
const fields=[['where','去处','pin'],['how','怎么去','train'],['when','什么时候','cal'],['tip','小贴士','tip'],['walk','顺路走走','walk']]
export const placeName=person=>curly(person.stamp.where||person.place).replace(/（[^）]*）/g,'').split(/[，,]/)[0].trim()

// A long address becomes a short title plus a quieter second line.
function placeTitle(person){
  const name=placeName(person), [head,...rest]=name.split(/\s*·\s*/)
  if(Array.from(name).length<=10||!rest.length)return `<h2>${wrap(name)}</h2>`
  return `<h2>${wrap(head)}</h2><p class="address">${wrap(rest.join(' · '))}</p>`
}
function cards(person,group){
  return group.cards.filter(id=>person.cards[id]).map(id=>({id,...person.cards[id]}))
}

// A phone should read the code off a laptop screen: about 150 bytes of plain text,
// so a small QR version gets at least 4 device pixels per module.
const bytes=s=>new TextEncoder().encode(s).length
const first=s=>curly(s||'').split(/[，。；]/)[0]
function fit(lines,limit){
  const out=[...lines]
  while(bytes(out.join('\n'))>limit&&out.length>2){
    const last=out.length-1, chars=Array.from(out[last])
    if(chars.length>8)out[last]=chars.slice(0,-1).join('')
    else out.pop()
  }
  return out.join('\n')
}
export function stationText(person){
  return fit(['叩门有礼·青岛｜'+person.stamp.gift,placeName(person),'地铁：'+first(person.stamp.how),'贴士：'+first(person.stamp.tip)],168)
}
export function routeText(order){
  const lines=order.map((k,i)=>`${i+1} ${STOPS[k]}·${METRO[k].replace(' 号线','号线').replace('五四广场站','')}`)
  return fit(['叩门有礼·青岛｜四站路线',...lines,'市区一天，崂山单独留一天'],200)
}

export function drawCode(canvas,text,size=216){
  const code=qr(0,'L')
  code.addData(String.fromCharCode(...new TextEncoder().encode(text)),'Byte')
  code.make()
  const n=code.getModuleCount(), total=n+8
  const zoom=(document.getElementById('stage').getBoundingClientRect().width/1920)||1
  const device=zoom*devicePixelRatio
  // Integer device pixels per module, never fewer than 4.
  const pitch=Math.max(4,Math.floor(size*device/total))
  canvas.width=canvas.height=total*pitch
  canvas.style.width=canvas.style.height=(total*pitch/device)+'px'
  canvas.dataset.modules=String(n)
  canvas.dataset.pitch=String(pitch)
  const c=canvas.getContext('2d')
  c.fillStyle='#fff';c.fillRect(0,0,canvas.width,canvas.height)
  c.fillStyle='#11211f'
  for(let row=0;row<n;row++)for(let col=0;col<n;col++){
    if(code.isDark(row,col))c.fillRect((col+4)*pitch,(row+4)*pitch,pitch,pitch)
  }
}

const notebook=document.getElementById('notebook')
let codeText='', codeSize=[216,560]
export function zoomCode(on){
  const canvas=notebook.querySelector('.qrrow canvas')
  if(!canvas)return
  notebook.classList.toggle('zoomCode',on)
  drawCode(canvas,codeText,codeSize[on?1:0])
}

export function travelPage(person,group){
  const receipt=group.stamps[person.key]||{date:'',note:''}
  const order=Math.max(1,group.met.indexOf(person.key)+1)||group.met.length
  const rows=fields.map(([key,title,image])=>
    `<div><i>${icon[image]}</i><p><b>${title}</b>${wrap(person.stamp[key]||'')}</p></div>`).join('')
  notebook.innerHTML=`<div class="page">
      <div class="kick">青岛手账 · 第 ${order} 站</div>${placeTitle(person)}
      <div class="imprint">${seal(person,receipt.date)}</div>
      <p class="note">${wrap(receipt.note||'')}<small>—— ${person.name}</small></p>
    </div><div class="page right">
      <div class="kick">${person.stamp.gift} · 游玩卡</div>
      <div class="info">${rows}</div>
      <div class="qrrow"><canvas role="img" aria-label="离线文字二维码"></canvas><p>用手机扫一扫<small>站名、地铁和一句贴士<br>纯文字 · 不联网 · 不含照片</small></p></div>
    </div>`
  codeText=stationText(person);codeSize=[200,600]
  drawCode(notebook.querySelector('canvas'),codeText,codeSize[0])
}

// ---------- Finale: the group's own route on a real coastline ----------
const COAST=[[120.70,36.30],[120.69,36.27],[120.675,36.245],[120.668,36.222],[120.684,36.198],[120.692,36.172],[120.688,36.152],[120.672,36.134],
  [120.645,36.124],[120.615,36.117],[120.585,36.111],[120.553,36.106],[120.522,36.101],[120.494,36.096],[120.476,36.092],[120.455,36.086],
  [120.432,36.076],[120.412,36.066],[120.398,36.056],[120.386,36.058],[120.372,36.049],[120.358,36.046],[120.348,36.052],[120.336,36.053],
  [120.326,36.057],[120.317,36.061],[120.305,36.059],[120.294,36.053],[120.285,36.045],[120.289,36.064],[120.299,36.081],[120.309,36.104],
  [120.321,36.13],[120.338,36.158],[120.356,36.188],[120.352,36.226],[120.318,36.258],[120.272,36.272],[120.24,36.28],[120.24,36.30]]
const HUANGDAO=[[120.24,36.052],[120.262,36.047],[120.27,36.026],[120.256,36.0],[120.24,35.995]]
const W=640,H=520,LON0=120.24,LAT1=36.30,K=W/((120.72-LON0)*Math.cos(36*Math.PI/180))
const project=([lon,lat])=>[(lon-LON0)*Math.cos(36*Math.PI/180)*K,(LAT1-lat)*K]
const pts=list=>list.map(p=>project(p).map(v=>v.toFixed(1)).join(' ')).join(' L')

function coastMap(order,where){
  const land=`M0 0 L${pts(COAST)} L0 ${project([0,36.30])[1]} Z`
  const huangdao=`M0 ${project(HUANGDAO[0])[1]} L${pts(HUANGDAO)} L0 ${H} Z`
  const waves=[[470,420],[560,470],[380,488],[140,470],[600,330],[60,250]].map(([x,y])=>`<path d="M${x} ${y} q12 -7 24 0 t24 0" />`).join('')
  const peaks=[[456,182],[492,150],[528,170],[562,192],[500,206]].map(([x,y])=>`<path d="M${x-26} ${y+18} L${x} ${y-14} L${x+26} ${y+18}" />`).join('')
  return `<g class="geo">
    <rect width="${W}" height="${H}" fill="#bfe2df"/>
    <path d="${land}" fill="#f6ecd2" stroke="#5f9690" stroke-width="3.5" stroke-linejoin="round"/>
    <path d="${huangdao}" fill="#f6ecd2" stroke="#5f9690" stroke-width="3.5" stroke-linejoin="round"/>
    <circle cx="${project([120.319,36.052])[0]}" cy="${project([120.319,36.052])[1]}" r="3.4" fill="#f6ecd2" stroke="#5f9690" stroke-width="2"/>
    <g fill="none" stroke="#6f9a8f" stroke-width="3" stroke-linejoin="round" opacity=".7">${peaks}</g>
    <g fill="none" stroke="#7fb3ad" stroke-width="3" stroke-linecap="round">${waves}</g>
    <g font-family="Noto Serif SC,serif" fill="#4c8580" font-weight="700">
      <text x="40" y="150" font-size="22" letter-spacing="6">胶州湾</text>
      <text x="420" y="440" font-size="30" letter-spacing="18">黄 海</text>
      <text x="210" y="70" font-size="20" fill="#9a8a6a" letter-spacing="4">青岛市区</text>
    </g></g>`
}

async function mapArt(){
  try{
    const response=await fetch('/art/v7/map.json',{cache:'no-store'})
    if(!response.ok)return null
    const data=await response.json()
    if(!data?.stations)return null
    const img=await picture('/art/v7/map.webp')
    return {img,data}
  }catch{return null}
}

function stationsLayer(order,point,script,speed){
  const delay=i=>((1.1+i*1.15)/speed).toFixed(2)+'s'
  const xy=order.map(point)
  // Curved legs between stops in the order this group actually visited.
  const legs=xy.slice(1).map(([x,y],i)=>{
    const [a,b]=xy[i], mx=(a+x)/2, my=(b+y)/2, dx=x-a, dy=y-b, bend=.13
    return `<path class="leg" d="M${a} ${b} Q${mx-dy*bend} ${my+dx*bend} ${x} ${y}" pathLength="1" style="animation-delay:${delay(i+.55)}"/>`
  }).join('')
  const labels=order.map((k,i)=>{
    const [x,y]=xy[i]
    const side={gull:[4,60,'middle'],wind:[22,62,'start'],brewer:[0,-78,'middle'],taoist:[0,-80,'middle']}[k]||[0,-58,'middle']
    return `<g class="stop" data-key="${k}" style="animation-delay:${delay(i)}" transform="translate(${x} ${y})">
      <circle r="31" fill="#fff9eb" stroke="#be392b" stroke-width="4"/>
      <image href="${portraitPath(k)}" x="-36" y="-38" width="72" height="72"/>
      <g transform="translate(24 -24)"><circle r="15" fill="#be392b"/><text class="num" y="7" text-anchor="middle" fill="#fff" font-size="19" font-weight="900" font-family="Noto Serif SC,serif">${i+1}</text></g>
      <g transform="translate(${side[0]} ${side[1]})" text-anchor="${side[2]}" font-family="Noto Serif SC,serif" stroke="#fdf6e6" stroke-width="7" paint-order="stroke" fill="#193e39">
        <text font-size="25" font-weight="900">${STOPS[k]}</text><text y="25" font-size="17" font-family="Noto Sans SC,sans-serif">${METRO[k]}</text></g>
    </g>`
  }).join('')
  return `<g class="route" fill="none" stroke="#be392b" stroke-width="5" stroke-dasharray="1" stroke-linecap="round">${legs}</g>${labels}`
}

function itinerary(order,script){
  const city=['gull','brewer','wind'].filter(k=>script[k])
  const stop=k=>`<li><b>${STOPS[k]}</b><span>${METRO[k]}</span></li>`
  return `<div class="plans">
    <section><h3>1 日走法 <small>市区三站</small></h3><ol>${city.map(stop).join('')}</ol><p>${wrap('傍晚到五四广场，看海边亮灯。')}</p></section>
    <section><h3>2 日走法 <small>崂山单独一天</small></h3><ol><li><b>第一天</b><span>栈桥 → 登州路 → 五四广场</span></li>${stop('taoist')}</ol><p>${wrap('崂山提前三天实名预约，一天走一两个游览区。')}</p></section>
  </div>`
}

function cardGrid(ring,script,group){
  const tiles=ring.flatMap(k=>{
    const ids=Object.keys(script[k].cards)
    // Wind's third card is either the sea or the old houses: one slot, whichever was chosen.
    const third=ids.filter(id=>/^wind-3/.test(id))
    const list=k==='wind'?[...ids.filter(id=>!/^wind-3/.test(id)),third.find(id=>group.cards.includes(id))||third[0]]:ids
    return list.filter(Boolean).slice(0,3).map(id=>({id,k,card:script[k].cards[id],got:group.cards.includes(id)}))
  })
  const count=tiles.filter(t=>t.got).length
  return `<h3 class="shelf">青岛小知识 <small>收下 ${count}/${tiles.length} 张</small></h3><div class="cards12">${tiles.map(({id,k,card,got},i)=>`<figure class="${got?'got':''}" style="animation-delay:${(.4+i*.08).toFixed(2)}s">
    <img alt="" src="${card.art}" data-fallback="${plate(id,k,card)}"><figcaption><b>${card.big}</b>${wrap(card.title)}</figcaption></figure>`).join('')}</div>`
}

export async function finale({ring,script},group,speed){
  const order=group.met.filter(k=>script[k])
  const art=await mapArt()
  let base,point
  if(art){
    const [w,h]=art.data.size||[art.img.naturalWidth,art.img.naturalHeight]
    base=`<image href="/art/v7/map.webp" width="${w}" height="${h}"/>`
    point=k=>{const [x,y]=art.data.stations[k]||[.5,.5];return [x<=1?x*w:x,y<=1?y*h:y]}
    base=`<svg class="map" viewBox="0 0 ${w} ${h}" role="img" aria-label="本组拜访路线">${base}${stationsLayer(order,point,script,speed)}</svg>`
  }else{
    // The three city stops sit within 5 km; nudge the badges apart, keep the order honest.
    const nudge={gull:[-4,10],wind:[10,8],brewer:[-16,-30],taoist:[0,0]}
    point=k=>project(GEO[k]).map((v,i)=>+(v+(nudge[k]?.[i]||0)).toFixed(1))
    base=`<svg class="map" viewBox="0 0 ${W} ${H}" role="img" aria-label="青岛海岸线与本组拜访路线">${coastMap(order)}${stationsLayer(order,point,script,speed)}</svg>`
  }
  notebook.innerHTML=`<div class="page"><div class="kick">我们的青岛手账 · 四站集齐</div>
      <h2>你们走过的青岛</h2>${base}
      <p class="legend">${order.map((k,i)=>`<span><i>${i+1}</i>${STOPS[k]}</span>`).join('')}</p>
      <p class="farewell">${wrap('四位住客托我们带句话：')}<br>${wrap('下次来青岛，门还为你们开着。')}</p></div>
    <div class="page right"><div class="kick">带走这条路线</div>
      ${itinerary(order,script)}
      ${cardGrid(ring,script,group)}
      <div class="qrrow"><canvas role="img" aria-label="离线文字路线二维码"></canvas><p>扫码带走四站路线<small>站名、地铁和走法 · 纯文字</small></p></div>
    </div>`
  for(const img of notebook.querySelectorAll('.cards12 img'))
    img.addEventListener('error',()=>{img.src=img.dataset.fallback;img.closest('figure').classList.add('plate')},{once:true})
  codeText=routeText(order);codeSize=[176,560]
  drawCode(notebook.querySelector('canvas'),codeText,codeSize[0])
}

export function collection({script,ring},group){
  const box=document.getElementById('collection')
  box.innerHTML=ring.filter(k=>group.stamps[k]||cards(script[k],group).length).map(k=>{
    const person=script[k],stamp=group.stamps[k]
    return `<section data-key="${k}"><h3>${placeName(person)}</h3>
      ${stamp?`<p>${wrap(stamp.note)}</p><canvas role="img" aria-label="离线文字二维码"></canvas>`:''}
      ${cards(person,group).map(c=>`<details><summary>${wrap(c.title)}</summary><img src="${c.art}" alt="" data-fallback="${plate(c.id||'',k,c)}"><p>${wrap(c.body)}</p></details>`).join('')}</section>`
  }).join('')
  if(!box.childElementCount)box.textContent='敲两下门，来收第一张知识卡吧。'
  // A missing painting falls back to the resident's world instead of a broken image.
  for(const img of box.querySelectorAll('img'))img.addEventListener('error',()=>{
    if(img.src.endsWith(img.dataset.fallback))img.remove()
    else img.src=img.dataset.fallback
  })
  for(const el of box.querySelectorAll('canvas'))drawCode(el,stationText(script[el.parentElement.dataset.key]),240)
}
