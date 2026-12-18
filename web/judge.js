// F2 · behind the scenes. Shows what the kiosk senses, live, and nothing is stored:
// values are drawn into canvases and replaced every frame; closing clears them.
const $=id=>document.getElementById(id)
const levels=new Float32Array(160)
let open=false, head=0, knocks=[], frame=0, hand=null, handAt=0, pushed=0

function draw(){
  frame=requestAnimationFrame(draw)
  const c=$('judgeWave').getContext('2d'), w=760, h=120
  c.clearRect(0,0,w,h)
  c.fillStyle='#ffffff14';c.fillRect(0,h/2,w,1)
  const step=w/levels.length
  for(let i=0;i<levels.length;i++){
    const v=levels[(head+i)%levels.length], a=Math.max(1.5,v*h*.46)
    c.fillStyle=v>.55?'#ffd27a':'#68eab5'
    c.fillRect(i*step,h/2-a,step-1.2,a*2)
  }
  const now=performance.now()
  if(now-pushed>140)judge.level(0)
  knocks=knocks.filter(k=>now-k.at<4200)
  for(const k of knocks){
    const x=w-(now-k.at)/4200*w
    c.strokeStyle='#ff8f6b';c.lineWidth=3;c.beginPath();c.moveTo(x,6);c.lineTo(x,h-6);c.stroke()
    c.fillStyle='#ff8f6b';c.font='bold 18px "Noto Sans SC",sans-serif';c.fillText(k.label,x+5,22)
  }
  const g=$('judgeHand').getContext('2d')
  g.clearRect(0,0,220,165)
  g.strokeStyle='#ffffff22';g.strokeRect(.5,.5,219,164)
  if(hand&&now-handAt<900){
    g.fillStyle='#5be0a4'
    for(const [x,y] of hand){g.beginPath();g.arc((1-x)*220,y*165,3.4,0,7);g.fill()}
  }else{
    g.fillStyle='#ffffff55';g.font='16px "Noto Sans SC",sans-serif';g.textAlign='center'
    g.fillText(hand?'等待手入镜':'本次未提供关键点',110,88);g.textAlign='left'
  }
}

export const judge={
  toggle(){
    open=!open
    $('judge').hidden=!open
    document.body.toggleAttribute('data-judge',open)
    cancelAnimationFrame(frame)
    if(open)frame=requestAnimationFrame(draw)
    else{levels.fill(0);knocks=[];hand=null;$('judgeCaption').textContent='—'}
    return open
  },
  level(v){
    levels[head]=Math.max(0,Math.min(1,v||0));head=(head+1)%levels.length;pushed=performance.now()
  },
  knock(label){knocks.push({at:performance.now(),label})},
  caption(text){if(open)$('judgeCaption').textContent=text||'—'},
  path(name,detail=''){
    $('judgePath').textContent=name?name+(detail?' · '+detail:''):'—'
    for(const li of document.querySelectorAll('#judgePaths li'))li.classList.toggle('on',li.dataset.path===name)
  },
  hand(points){if(points?.length){hand=points;handAt=performance.now()}},
  reset(){levels.fill(0);knocks=[];hand=null;this.path(null);if(open)$('judgeCaption').textContent='—'}
}
