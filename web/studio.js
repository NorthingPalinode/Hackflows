import { picture } from './ticket.js'

// The last displayed frame becomes the keepsake. No second shutter or camera reopen.
export async function studio(person,canvas,actors,rehearsal) {
  const [portrait,back]=await Promise.all([picture('/portraits/'+person.key+'.png'),picture('/scenes/'+person.key+'.webp')])
  const c=canvas.getContext('2d')
  let disposed=false,heldPose=null
  const W=1600,H=960
  const time=new Date().toLocaleDateString('zh-CN',{year:'numeric',month:'2-digit',day:'2-digit'}).replaceAll('/','.')
  function reset() {canvas.width=1;canvas.height=1}
  function dispose() {disposed=true;heldPose=null;reset()}
  // This second canvas holds only the resident, never any pixels from the camera.
  // Draw the 3D pose once so it stays identical through lineup, count-in and print.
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
  function paint(frame){
    if(disposed)return
    if(canvas.width!==W){canvas.width=W;canvas.height=H}
    c.fillStyle='#fff1d8';c.fillRect(0,0,W,H)
    c.save()
    c.beginPath();c.rect(24,24,1552,820);c.clip()
    const scale=Math.max(1552/back.width,820/back.height)
    c.drawImage(back,800-back.width*scale/2,424-back.height*scale/2,back.width*scale,back.height*scale)
    c.fillStyle='#53281418';c.fillRect(0,0,W,H)
    const fw=frame.naturalWidth||frame.width,fh=frame.naturalHeight||frame.height
    const factor=Math.min(1090/fw,820/fh)
    const iw=Math.round(fw*factor),ih=Math.round(fh*factor)
    // Preserve the entire camera field and mirror it only once.
    c.save()
    c.translate(24+iw,24+(820-ih)/2)
    c.scale(-1,1)
    c.drawImage(frame,0,0,iw,ih)
    c.restore()
    const fade=c.createLinearGradient(24+iw-45,0,24+iw+20,0)
    fade.addColorStop(0,'#fff0d500');fade.addColorStop(.7,'#fff0d5df');fade.addColorStop(.76,'#fff0d5');fade.addColorStop(1,'#fff0d500')
    c.fillStyle=fade;c.fillRect(24+iw-45,24,65,820)
    c.fillStyle='#271e1440';c.beginPath();c.ellipse(1314,775,179,24,0,0,Math.PI*2);c.fill()
    c.shadowBlur=21;c.shadowColor='#321e1040';c.shadowOffsetY=12
    const pose=residentPose()
    const size=person.key==='taoist'?650:727
    c.drawImage(pose,1314-size/2,776-size*.87,size,size)
    c.restore()
    c.strokeStyle='#936433';c.lineWidth=2;c.strokeRect(12,12,1576,936)
    c.fillStyle='#922c20';c.fillRect(49,868,95,51)
    c.font='bold 35px "STZhongsong", SimSun,serif';c.fillStyle='#fff3da';c.textAlign='center'
    c.fillText('青岛',96,906)
    c.textAlign='left';c.fillStyle='#153e39';c.font='bold 47px "STZhongsong", SimSun,serif'
    c.fillText('和'+person.name+'在一起',169,911,750)
    c.textAlign='right';c.fillStyle='#765336';c.font='33px "Microsoft YaHei",sans-serif'
    c.fillText(rehearsal?'彩排示意图  ·  '+person.place:person.place+'   /   '+time,1549,906,584)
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
