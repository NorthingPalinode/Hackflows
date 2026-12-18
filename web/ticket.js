// Print at full resolution. Source media is the same GLB portrait and location as the visit.
import qr from './vendor/qr.js'
const inks = {gull:'#124956',brewer:'#653715',taoist:'#183f42',wind:'#392f59'}
const red='#9c311c', gold='#b78949', paper='#ffedc8'
const serif='"STZhongsong","Songti SC",SimSun,serif'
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

export function drawCode(canvas,ticket) {
  // Text QR only. No login, URL, photo, local file path or hosted visitor record.
  const text=['青岛 · 叩门有礼'+(ticket.entry==='demo'?'（彩排）':''),
    ticket.resident+'｜'+ticket.gift,ticket.note,ticket.code+'  '+ticket.issued].join('\n')
  const bytes=new TextEncoder().encode(text)
  const code=qr(8,'M')
  code.addData(String.fromCharCode(...bytes),'Byte')
  code.make()
  const n=code.getModuleCount(), pitch=8
  canvas.width=canvas.height=(n+8)*pitch
  const c=canvas.getContext('2d')
  c.fillStyle='#fff';c.fillRect(0,0,canvas.width,canvas.height)
  c.fillStyle='#11211f'
  for(let row=0;row<n;row++)for(let col=0;col<n;col++){
    if(code.isDark(row,col))c.fillRect((col+4)*pitch,(row+4)*pitch,pitch,pitch)
  }
}

export function paperStock(ctx,width,height) {
  ctx.fillStyle=paper
  ctx.fillRect(0,0,width,height)
  // Deterministic flecks keep the on-screen stock identical to the download.
  let seed=21273
  function rnd(){seed=(Math.imul(1664525,seed)+1013904223)>>>0;return seed/4294967296}
  ctx.fillStyle='#83381718'
  for(let i=0;i<12000;i++) ctx.fillRect(rnd()*width,rnd()*height,1+3*rnd(),.5+rnd())
}

function line(ctx,x,y,x2,y2,w=2,color=gold) {
  ctx.strokeStyle=color
  ctx.lineWidth=w
  ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x2,y2);ctx.stroke()
}

function seal(c, text, x, y) {
  c.save();c.translate(x,y);c.rotate(-.135)
  c.strokeStyle=red
  c.fillStyle='#ffedcced'
  for(const radius of [92,81]){
    c.beginPath();c.arc(0,0,radius,0,Math.PI*2)
    if(radius===92)c.fill()
    c.lineWidth=radius===92?6:2;c.stroke()
  }
  c.fillStyle=red;c.textAlign='center'
  c.font='bold 23px Georgia';c.fillText('QINGDAO',0,-40)
  c.font='bold 53px '+serif;c.fillText(text,0,18)
  line(c,-46,35,46,35,2,red)
  c.font='bold 22px '+serif;c.fillText('叩门有礼',0,61)
  c.restore()
}

export async function ticketImage(ticket,person) {
  const [scene,portrait]=await Promise.all([picture('/scenes/'+person.key+'.webp'),picture('/portraits/'+person.key+'.png')])
  const canvas=document.createElement('canvas')
  const w=canvas.width=1600, h=canvas.height=768
  const c=canvas.getContext('2d')
  const ink=inks[person.key]
  paperStock(c,w,h)
  const label=(s,x,y,font,color=ink,max=1400)=>{
    c.fillStyle=color; c.font=font; c.fillText(s,x,y,max)
  }
  c.save()
  c.beginPath();c.rect(37,328,1086,403);c.clip()
  c.globalCompositeOperation='multiply'
  c.filter='saturate(.82) contrast(1.07)'
  c.drawImage(scene,37,260,1086,611)
  c.filter='none';c.globalCompositeOperation='source-over'
  const wash=c.createLinearGradient(0,328,0,530)
  wash.addColorStop(0,paper);wash.addColorStop(.41,'#ffedc8d1');wash.addColorStop(1,'#ffedc800')
  c.fillStyle=wash;c.fillRect(37,328,1086,203)
  c.restore()
  for(const [offset,width] of [[19,6],[32,2]]) {
    c.strokeStyle=ink;c.lineWidth=width;c.strokeRect(offset,offset,w-2*offset,h-2*offset)
  }
  line(c,1124,34,1124,734,2,ink)
  c.setLineDash([12,10]);line(c,1154,0,1154,h,3,ink);c.setLineDash([])
  c.fillStyle='#000'
  c.globalCompositeOperation='destination-out'
  for(const [x,y,r] of [[1154,0,31],[1154,h,31],[0,h/2,25],[w,h/2,25]]){
    c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fill()
  }
  c.globalCompositeOperation='source-over'
  label('叩门有礼',76,107,'bold 43px '+serif,red)
  line(c,275,90,361,90,3,red)
  label(ticket.entry==='demo'?'青岛纪念票 · 彩排':'青岛纪念票',390,104,'bold 35px '+serif,red)
  c.textAlign='right'
  label(ticket.issued.replaceAll('-',' . '),1070,104,'32px Georgia',red)
  c.textAlign='left'
  line(c,76,134,1069,134)
  label(person.gift,71,302,'bold 154px '+serif)
  label(ticket.note,80,383,'bold 41px '+serif,ink,916)
  seal(c,ticket.response==='skip'?'到访':person.seal,959,264)
  c.textAlign='center'
  label('Q I N G D A O',1361,104,'bold 31px Georgia',red)
  c.save()
  c.beginPath();c.arc(1361,297,162,0,Math.PI*2)
  c.fillStyle='#fff8e4';c.fill();c.lineWidth=3;c.strokeStyle=gold;c.stroke();c.clip()
  const size=({brewer:431,gull:458,taoist:393,wind:370})[person.key]
  c.drawImage(portrait,1361-size/2,303-size/2,size,size)
  c.restore()
  label(person.name,1361,526,'bold 54px '+serif)
  label(ticket.choice?'「'+ticket.choice+'」':person.place,1361,592,'bold 36px '+serif,red,351)
  line(c,1208,630,1516,630)
  label(ticket.code,1361,694,'33px Georgia',ink,343)
  return canvas
}

const storageKey='qingdao.stubs.v3'
export function collection(){
  try {
    const entries=JSON.parse(localStorage.getItem(storageKey))
    return entries&&typeof entries==='object'?entries:{}
  } catch { return {} }
}

export function collect(key,ticket){
  if (ticket.entry==='demo' || ticket.response==='demo') return
  const records=collection()
  records[key]=ticket
  try { localStorage.setItem(storageKey,JSON.stringify(records)) } catch { /* Storage is optional. */ }
}
