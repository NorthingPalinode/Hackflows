// Small stage props share the character's lights, projection and depth buffer.
import * as T from './vendor/scene.js'
const v=(...p)=>new T.Vector3(...p)
const clamp=x=>Math.max(0,Math.min(1,x))
const smooth=x=>(x=clamp(x),x*x*(3-2*x))
const {sin,cos,PI}=Math
const palettes={
  brewer:[0xb95412,0x3c8250],gull:[0x21768c,0xde5931],
  taoist:[0x244899,0xe94828],wind:[0xcc281e,0x8f2524]
}
function add(parent,geo,color,x=0,y=0,z=0,shine=.46){
  const material=new T.MeshStandardMaterial({color,roughness:shine,metalness:.02})
  const part=new T.Mesh(geo,material)
  part.position.set(x,y,z)
  parent.add(part)
  return part
}
function oval(parent,radii,color,...position){
  const part=add(parent,new T.SphereGeometry(1,30,22),color,...position)
  part.scale.set(...radii)
  return part
}
function block(parent,size,color,...position){
  const radius=Math.min(.016,Math.min(...size)*.42)
  return add(parent,new T.RoundedBoxGeometry(...size,3,radius),color,...position)
}

function box(root,key){
  const [paint,thread]=palettes[key]
  const amber=0xffc550, honey=0xf7b745
  const pack=new T.Group(), lid=new T.Group()
  pack.add(lid);root.add(pack)
  block(pack,[.493,.36,.408],paint)
  block(pack,[.5,.014,.414],amber,0,-.158,0)
  block(pack,[.5,.018,.414],amber,0,.145,0)
  block(pack,[.071,.367,.414],honey)
  block(pack,[.498,.367,.071],honey)
  block(lid,[.53,.098,.441],paint,0,.175,0)
  block(lid,[.534,.014,.445],amber,0,.14,0)
  block(lid,[.075,.103,.448],amber,0,.175,0)
  block(lid,[.536,.103,.073],amber,0,.176,0)
  for(const d of [-1,1]){
    const curve=new T.CubicBezierCurve3(v(.01*d,.248,0),v(.27*d,.444,.012),
      v(.21*d,.191,-.024),v(.014*d,.248,0))
    const bow=add(lid,new T.TubeGeometry(curve,50,.022,10,false),amber)
    bow.scale.z=1.7
    for(let i=0;i<3;i++){
      const dot=oval(pack,[.008,.008,.008],amber,d*(.145+.035*i),-.026,.207)
      dot.scale.multiplyScalar(1-i*.14)
    }
  }
  oval(lid,[.046,.044,.044],0xffdb82,0,.254,.005)
  const tag=add(pack,new T.CylinderGeometry(.108,.108,.024,64),amber,0,-.021,.218)
  tag.rotation.x=PI/2
  const seal=add(pack,new T.CircleGeometry(.092,64),thread,0,-.021,.232)
  const canvas=document.createElement('canvas');canvas.width=canvas.height=256
  const ctx=canvas.getContext('2d')
  ctx.fillStyle='#fff3c3';ctx.fillRect(0,0,256,256)
  ctx.strokeStyle='#c78028';ctx.lineWidth=5;ctx.beginPath();ctx.arc(128,128,118,0,PI*2);ctx.stroke()
  ctx.fillStyle='#932514';ctx.textAlign='center';ctx.font='bold 157px "STZhongsong",SimSun,serif'
  ctx.fillText('礼',128,181)
  const texture=new T.CanvasTexture(canvas);texture.colorSpace=T.SRGBColorSpace
  seal.material.map=texture;seal.material.color.set(0xffffff)
  // The linear and quadratic terms in the final interval pull the parcel into
  // the collection slot. No emulated action ever reaches a real actuator.
  return (phase,t,still)=>{
    pack.visible=phase==='gift'
    if(!pack.visible)return
    const p=still ? .52:clamp(t/2.24)
    const pop=smooth(p/.42),fall=clamp((p-.68)/.32)
    const bounce=sin(PI*clamp(p/.66))
    pack.rotation.set(.13+.21*bounce,.4*sin(p*5-.6),.12*sin(p*9))
    pack.position.set(.064*sin(p*PI*2),.13+.118*bounce-.75*fall*fall,.96)
    pack.scale.setScalar(.07+.73*pop+.039*sin(p*6*PI))
    lid.position.y=.054*sin(PI*clamp((p-.42)/.19))
    lid.rotation.z=.038*sin(PI*clamp((p-.46)/.18))
  }
}

function fish(root){
  const body=new T.Group(),tail=new T.Group()
  root.add(body);body.add(tail)
  tail.position.x=.12
  for(const side of [-1,1]){
    const flap=oval(tail,[.076,.029,.019],0xff6423,.029,.037*side,0,.36)
    flap.rotation.z=side*.72
  }
  oval(body,[.15,.089,.082],0xff9327,0,0,0,.3)
  oval(body,[.118,.045,.066],0xffdb85,-.005,-.047,0,.3)
  oval(body,[.06,.028,.014],0xff6324,.022,.079,0,.46).rotation.z=.13
  for(const d of [1,-1]){
    const fin=oval(body,[.052,.024,.012],0xff6a21,.041,-.006,d*.075)
    fin.rotation.z=-.49
    oval(body,[.035,.038,.018],0xfffcde,-.071,.017,d*.065,.24)
    oval(body,[.018,.021,.01],0x211712,-.082,.016,d*.081,.18)
    oval(body,[.006,.006,.004],0xffffff,-.086,.025,d*.091)
  }
  const mouth=add(body,new T.TorusGeometry(.013,.005,12,28),0xdf450f,-.137,-.01,.023)
  mouth.rotation.y=-1.22
  return (phase,elapsed,still)=>{
    const p=clamp((elapsed-.27)/2.05)
    body.visible=phase==='reward'&&(still||p>0&&p<1)
    if(!body.visible)return
    const t=still ? .35:p
    tail.rotation.y=sin(t*39)*.64
    body.rotation.set(.19*sin(t*18),-.5+.41*sin(5*t),-.3+1.43*t*t)
    body.position.set(-.36+.105*t-.07*sin(t*5),.45+.231*sin(PI*t)-.92*t**3,.92)
    body.scale.setScalar(smooth(t/.17)*(.85+.35*t))
  }
}

function fritter(root) {
  const pair=new T.Group()
  root.add(pair)
  for(const side of [-1,1]){
    const stick=add(pair,new T.CapsuleGeometry(.045,.295,10,25),side===1?0xea8b1b:0xf89f24,side*.038,0,0,.72)
    const attr=stick.geometry.attributes.position
    for(let i=0;i<attr.count;i++){
      const x=attr.getX(i), y=attr.getY(i), z=attr.getZ(i)
      const bump=.034*sin(y*130+x*221)+.028*sin(z*132+y*210)
      attr.setXYZ(i,x*(1+bump),y,z*(1+bump))
    }
    stick.geometry.computeVertexNormals()
    for(let i=1;i<=24;i++){
      const x=.032*sin(i*57),y=.159*cos(i*2.08),z=Math.sqrt(.046**2-x*x)
      oval(stick,[.003,.005,.002],0xffdc79,x,y,z)
    }
  }
  return (phase,elapsed,still)=>{
    const p=clamp((elapsed-.19)/1.92)
    pair.visible=phase==='reward'&&(still||p>0&&p<1)
    if(!pair.visible)return
    const t=still ? .48:p
    pair.position.set(.185+.229*sin(PI*t)-.27*t*t,.36+.255*sin(t*PI)-.97*t**5,1+.16*t)
    pair.rotation.set(-.15-.33*t,.3+.54*sin(6*t),-.3-1.98*t)
    pair.scale.setScalar(smooth(t/.24)*(.72+.72*t))
  }
}

export function props(scene,key){
  const pack=box(scene,key)
  const action=key==='gull'?fritter(scene):key==='taoist'?fish(scene):null
  return (phase,t,still)=>{
    pack(phase,t,still)
    action?.(phase,t,still)
  }
}
