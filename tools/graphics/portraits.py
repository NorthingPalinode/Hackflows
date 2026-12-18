"""Offline GLB inspection and transparent stand-ins for devices without WebGL2."""
import argparse
import base64
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
FILES = {"brewer": "啤酒小人", "gull": "海鸥阿白", "taoist": "海豹道士", "wind": "五月的风"}
OUT = ROOT / "web" / "portraits"

def respond(route):
    path = urlsplit(route.request.url).path
    if path == "/":
        return route.fulfill(content_type="text/html", body="<body></body>")
    if path.endswith(".js"):
        file = (ROOT / "web" / path[1:]).resolve()
        if file.is_relative_to(ROOT / "web") and file.is_file():
            return route.fulfill(path=file, content_type="text/javascript")
    if path.startswith("/models/") and Path(path).stem in FILES:
        model = ROOT / "ip设计参考" / (FILES[Path(path).stem] + "3d模型.glb")
        return route.fulfill(path=model, content_type="model/gltf-binary")
    route.abort()

PROBE = """async keys => {
 const T = await import('/vendor/scene.js');
 const canvas = document.createElement('canvas');
 canvas.width=1000; canvas.height=1000; document.body.append(canvas)
 const ctx=canvas.getContext('2d'); ctx.fillStyle='#dfd7c7'; ctx.fillRect(0,0,1000,1000)
 const renderer = new T.WebGLRenderer({alpha:true,antialias:true})
 renderer.setSize(480,480)
 const scene = new T.Scene()
 const cam = new T.OrthographicCamera(-.58,.58,.58,-.58,.001,500)
 cam.position.set(0,0,5)
 const keyLight = new T.DirectionalLight(0xfff4e8, 2)
 keyLight.position.set(-3,4,5)
 scene.add(new T.HemisphereLight(0xfffffa,0xffe7d7,1.7),keyLight)
 const loader = new T.GLTFLoader(), info={}
 const round = v => v.toArray().map(x=>Math.round(x*1000)/1000)
 for (const [i,key] of keys.entries()) {
   const {scene:mesh}=await loader.loadAsync('/models/'+key+'.glb')
   const bounds = new T.Box3().setFromObject(mesh,true)
   const scale = 1/Math.max(...bounds.getSize(new T.Vector3()).toArray())
   mesh.updateMatrixWorld(true)
   info[key]=[round(bounds.min),round(bounds.max)]
   mesh.traverse(node=>{
     if(node.isMesh || ['Head','R_Upperarm','L_Upperarm','R_Forearm','R_Hand','L_Hand'].includes(node.name)){
       const box=new T.Box3().setFromObject(node,true)
       info[key].push([node.name,round(node.getWorldPosition(new T.Vector3())),...node.isMesh?[round(box.min),round(box.max)]:[round(node.getWorldQuaternion(new T.Quaternion()))]])
     }
   })
   const center=bounds.getCenter(new T.Vector3())
   const parent=new T.Group(), pivot=new T.Group()
   pivot.add(mesh); pivot.position.copy(center).multiplyScalar(-1)
   parent.add(pivot); parent.scale.setScalar(scale);scene.add(parent)
   for (let j=0;j<4;j++){
     parent.rotation.y=[0,Math.PI/2,-Math.PI/2,Math.PI][j]
     renderer.render(scene,cam); ctx.drawImage(renderer.domElement,j*250,i*250,250,250)
   }
   scene.remove(parent)
 }
 return {info,img:canvas.toDataURL('image/jpeg',.93)}
}"""
RENDER = """async key => {
 const {portrait}=await import('/actor.js')
 return await portrait(key)
}"""

def decode(url):
    return base64.b64decode(url.split(",")[1])

if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--inspect", action="store_true")
    cli.add_argument("--key", choices=FILES)
    args = cli.parse_args()
    with sync_playwright() as lib:
        browser = lib.chromium.launch(channel="msedge", headless=True,
            args=["--enable-unsafe-swiftshader", "--mute-audio", "--disable-background-networking"])
        page = browser.new_page()
        page.route("**/*", respond)
        page.on("console", lambda msg: print(msg.text[:200]) if msg.type in ("error", "warning") else None)
        page.goto("http://127.0.0.1/")
        if args.inspect:
            result = page.evaluate(PROBE, list(FILES))
            (ROOT / ".local").mkdir(exist_ok=True)
            (ROOT / ".local/models.jpg").write_bytes(decode(result["img"]))
            for name, rows in result["info"].items():
                print(name, *rows, sep="\n")
        else:
            OUT.mkdir(exist_ok=True)
            for key in [args.key] if args.key else FILES:
                (OUT / f"{key}.png").write_bytes(decode(page.evaluate(RENDER, key)))
        browser.close()
