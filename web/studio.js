import { picture, placeName } from './ticket.js'
import { portraitPath } from './graphics.js'

// A postcard, not a split screen: the visitors' frame is a soft-edged window into the
// resident's world and the resident stands in front of its edge, in the same picture.
// The last displayed frame becomes the keepsake. No second shutter or camera reopen.
export async function studio(person,canvas,actors,rehearsal) {
  const [portrait,back]=await Promise.all([picture(portraitPath(person.key)),picture('/art/v7/'+person.key+'.webp')])
  const c=canvas.getContext('2d')
  let disposed=false,heldPose=null
  const W=1600,H=960, M=34, PH=760
  const today=new Date()
  const date=`${today.getFullYear()} · ${today.getMonth()+1} · ${today.getDate()}`
  const place=placeName(person).split(' · ')[0]
  function reset() {canvas.width=1;canvas.height=1}
  function dispose() {disposed=true;heldPose=null;reset()}
  // This second canvas holds only the resident, never any pixels from the camera.
  function residentPose(){
    if(heldPose)return heldPose
    const render=actors?.photo?.()
    if(!render)return heldPose=portrait
    const copy=document.createElement('canvas')
    copy.width=render.width
    copy.height=render.height
    copy.getContext('2d').drawImage(render,0,0)
    return heldPose=copy
  }
  function postmark(x,y){
    c.save();c.translate(x,y);c.rotate(-.18)
    c.strokeStyle='#b8332899';c.lineWidth=3
    c.beginPath();c.arc(0,0,74,0,Math.PI*2);c.stroke()
    c.beginPath();c.arc(0,0,62,0,Math.PI*2);c.stroke()
    c.fillStyle='#b83328bb';c.textAlign='center'
    c.font='900 30px "Noto Serif SC",SimSun,serif';c.fillText('青 岛',0,-8)
    c.font='19px Georgia,serif';c.fillText(date,0,24)
    for(let i=0;i<4;i++){c.beginPath();c.moveTo(84,-30+i*20);c.bezierCurveTo(130,-44+i*20,170,-16+i*20,230,-30+i*20);c.stroke()}
    c.restore()
  }
  function paint(frame){
    if(disposed)return
    if(canvas.width!==W){canvas.width=W;canvas.height=H}
    // Card stock and a thin deckle.
    c.fillStyle='#fffaf0';c.fillRect(0,0,W,H)
    c.strokeStyle='#e2d3b4';c.lineWidth=2;c.strokeRect(12,12,W-24,H-24)
    c.save()
    c.beginPath();c.roundRect(M,M,W-2*M,PH,14);c.clip()
    const scale=Math.max((W-2*M)/back.width,PH/back.height)
    c.drawImage(back,W/2-back.width*scale/2,M+PH/2-back.height*scale/2,back.width*scale,back.height*scale)
    if(frame){
      const fw=frame.naturalWidth||frame.width,fh=frame.naturalHeight||frame.height
      const factor=Math.min(1080/fw,(PH-40)/fh)
      const iw=Math.round(fw*factor),ih=Math.round(fh*factor)
      const x0=M+40,y0=M+20
      // Feathered on every side so the room behind the visitors melts into the world.
      const layer=document.createElement('canvas')
      layer.width=iw;layer.height=ih
      const g=layer.getContext('2d')
      g.save()
      // Synthetic sample art already has the same orientation as its matching print.
      if(!rehearsal){g.translate(iw,0);g.scale(-1,1)}
      g.drawImage(frame,0,0,iw,ih)
      g.restore()
      g.globalCompositeOperation='destination-in'
      const fade=110
      const lr=g.createLinearGradient(0,0,iw,0)
      lr.addColorStop(0,'#0000');lr.addColorStop(fade/iw,'#000');lr.addColorStop(1-fade*1.6/iw,'#000');lr.addColorStop(1,'#0000')
      g.fillStyle=lr;g.fillRect(0,0,iw,ih)
      const tb=g.createLinearGradient(0,0,0,ih)
      tb.addColorStop(0,'#0000');tb.addColorStop(fade*.7/ih,'#000');tb.addColorStop(1-fade*.6/ih,'#000');tb.addColorStop(1,'#0000')
      g.fillStyle=tb;g.fillRect(0,0,iw,ih)
      c.drawImage(layer,x0,y0)
    }
    // A warm grade over the whole picture ties the two light sources together.
    const grade=c.createLinearGradient(0,M,0,M+PH)
    grade.addColorStop(0,'#ffe6b812');grade.addColorStop(1,'#5a2a1022')
    c.fillStyle=grade;c.fillRect(M,M,W-2*M,PH)
    c.fillStyle='#271e1440';c.beginPath();c.ellipse(1240,M+PH-36,170,22,0,0,Math.PI*2);c.fill()
    c.shadowBlur=24;c.shadowColor='#321e1050';c.shadowOffsetY=12
    const pose=residentPose()
    const size=person.key==='taoist'?640:person.key==='wind'?600:700
    c.drawImage(pose,1240-size/2,M+PH-30-size*.87,size,size)
    c.restore()
    // Caption strip: place tag, handwriting, date.
    c.fillStyle='#922c20';c.beginPath();c.roundRect(M+12,M+PH+40,104,56,6);c.fill()
    c.font='bold 34px "Noto Serif SC",SimSun,serif';c.fillStyle='#fff3da';c.textAlign='center'
    c.fillText('青岛',M+64,M+PH+80)
    c.textAlign='left';c.fillStyle='#153e39';c.font='normal 52px MaShan,KaiTi,serif'
    c.fillText('和'+person.name+'在'+place,M+140,M+PH+86,820)
    c.textAlign='right';c.fillStyle='#765336';c.font='26px "Noto Sans SC",sans-serif'
    c.fillText(rehearsal?'彩排示意 · '+date:'叩门有礼 · '+date,W-M-250,M+PH+84)
    postmark(W-M-120,M+PH+62)
  }
  async function live(jpeg,admit=()=>true){
    const bytes=Uint8Array.from(atob(jpeg),x=>x.charCodeAt(0))
    const frame=await createImageBitmap(new Blob([bytes],{type:'image/jpeg'}))
    try{
      if(disposed||!admit())return false
      paint(frame)
      return true
    }finally{frame.close()}
  }
  return {live,paint,reset,dispose}
}
