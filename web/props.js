// Small stage props share the character's lights, projection and depth buffer.
import * as T from './vendor/scene.js'
const clamp=x=>Math.max(0,Math.min(1,x))
const smooth=x=>(x=clamp(x),x*x*(3-2*x))
const {sin,cos,PI}=Math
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
    // A small piece arcs into the wing, then disappears into the held fritter.
    pair.position.set(.51-.364*t,.18+.3*t+.31*sin(PI*t),.98-.6*t)
    pair.rotation.set(-.15-.33*t,.3+.54*sin(6*t),-.8+2.65*sin(PI*t))
    pair.scale.setScalar(.68*smooth(t/.18)*(1-smooth((t-.76)/.24)))
  }
}

function toast(root,source){
  const hand=source.getObjectByName('R_Hand')
  const cup=new T.Group()
  root.add(cup)
  add(cup,new T.CylinderGeometry(.073,.057,.176,32),0xf9b13f)
  for(const y of [-.081,.086]){
    const rim=add(cup,new T.TorusGeometry(y>0?.073:.058,.008,10,36),0xfff0c7,0,y)
    rim.rotation.x=PI/2
  }
  const straw=add(cup,new T.CylinderGeometry(.008,.008,.12,12),0x178768,-.038,.133,0)
  straw.rotation.z=.28
  for(let i=0;i<7;i++){
    oval(cup,[.024,.017,.023],0xfff3cf,.05*sin(i),.09+.009*sin(i*12),.047*cos(i))
  }
  const handle=add(cup,new T.TorusGeometry(.045,.011,12,30),0xffe5ab,.073,.006,0)
  handle.scale.x=.89
  return (phase,elapsed,still)=>{
    const t=still?.8:elapsed
    cup.visible=!!hand&&(phase==='reward'||phase==='miss')&&t<2.08
    if(!cup.visible)return
    hand.getWorldPosition(cup.position)
    cup.position.add(new T.Vector3(-.115,.041,.052))
    cup.rotation.z=-.18*sin(t*3.8)
    cup.scale.setScalar(smooth(t/.32)*(1-smooth((t-1.55)/.53)))
  }
}

export function props(scene,key,source){
  const action=key==='gull'?fritter(scene):key==='taoist'?fish(scene):key==='brewer'?toast(scene,source):null
  return (phase,t,still)=>{
    action?.(phase,t,still)
  }
}
