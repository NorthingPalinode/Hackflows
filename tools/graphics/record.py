"""Record the local, hands-free rehearsal in an isolated Edge context.
Only this tab's Web Audio bus is captured; no microphone or display capture.
"""
import argparse
import base64
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from knock.__main__ import Handler, Station, ThreadingHTTPServer

RECORD = """
(() => {
  const connect=AudioNode.prototype.connect;
  const chunks=[];
  let capture;
  window.finishSound=()=>new Promise(resolve=>{
    if(!capture)throw Error('No stage mix');
    capture.onstop=async()=>{
      const raw=new Uint8Array(await new Blob(chunks).arrayBuffer())
      let binary=''
      for(let i=0;i<raw.length;i+=8192)binary+=String.fromCharCode(...raw.slice(i,i+8192))
      resolve([window.audioEpoch, btoa(binary)])
    }
    capture.stop()
  })
  AudioNode.prototype.connect=function(dest,...args) {
    if(dest===this.context.destination&&!capture){
      const port=this.context.createMediaStreamDestination()
      connect.call(this,port)
      capture=new MediaRecorder(port.stream,{mimeType:'audio/webm;codecs=opus',audioBitsPerSecond:128000})
      capture.ondataavailable=e=>chunks.push(e.data)
      window.audioEpoch=Date.now()/1000
      capture.start(1000)
    }
    return connect.call(this,dest,...args)
  }
  window.cues=[]
  window.inputs=0
  for (const event of ['click','touchstart','pointerdown','keydown'])
    addEventListener(event,()=>window.inputs++)
  document.addEventListener('DOMContentLoaded',()=>{
    new MutationObserver(()=>{
      window.cues.push([document.body.dataset.phase,document.body.dataset.key,Date.now()/1000])
    }).observe(document.body,{attributes:true,attributeFilter:['data-phase']})
  })
})()
"""

def record(folder, count, width, height):
    stamps=[]
    errors=[]
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server, sync_playwright() as pw:
        server.station=Station()
        threading.Thread(target=server.serve_forever,daemon=True).start()
        browser=pw.chromium.launch(channel="msedge",headless=True,args=[
            "--autoplay-policy=no-user-gesture-required","--mute-audio",
            "--disable-background-networking","--enable-unsafe-swiftshader",
            "--disable-background-timer-throttling","--disable-renderer-backgrounding"])
        page=browser.new_page(viewport={"width":width,"height":height},device_scale_factor=1)
        page.add_init_script(RECORD)
        page.on("pageerror",lambda e: errors.append(str(e)))
        session=page.context.new_cdp_session(page)
        def inspect(expression):
            res=session.send("Runtime.evaluate",{"expression":expression,"returnByValue":True,
                                                 "userGesture":False,"awaitPromise":True})
            return res["result"]["value"]

        def capture(data):
            idx=len(stamps)
            stamp=data["metadata"]["timestamp"]
            if not stamps or stamp-stamps[-1]>=.030:
                stamps.append(stamp)
                (folder/f"f{idx}.jpg").write_bytes(base64.b64decode(data["data"]))
            session.send("Page.screencastFrameAck",{"sessionId":data["sessionId"]})
        session.on("Page.screencastFrame",capture)
        page.goto(f"http://127.0.0.1:{server.server_port}/",wait_until="domcontentloaded")
        session.send("Page.startScreencast",{"format":"jpeg","quality":94,
                     "maxWidth":width,"maxHeight":height,"everyNthFrame":1})
        try:
            limit=time.monotonic()+count*124
            recent=None
            while time.monotonic()<limit:
                page.wait_for_timeout(230)
                cues=inspect("window.cues")
                if cues and cues[-1][0]!=recent:
                    recent=cues[-1][0]
                    print(len(stamps),cues[-1][:2],flush=True)
                if sum(c[0]=="door" for c in cues)>count:
                    page.wait_for_timeout(1200)
                    break
            else:
                raise TimeoutError("No complete pass")
            session.send("Page.stopScreencast")
            audio_start,audio=inspect("window.finishSound()")
            assert inspect("window.inputs===0 && !navigator.userActivation.hasBeenActive")
            assert not errors,errors
            (folder/"mix.webm").write_bytes(base64.b64decode(audio))
        finally:
            browser.close()
            server.shutdown()
    print("Captured",len(stamps),"frames",round(stamps[-1]-stamps[0],2),"seconds",
          "initial audio offset",round(audio_start-stamps[0],3),"s",flush=True)
    return stamps,audio_start


def mux(folder, output, stamps, audio_start):
    lines=[]
    for i,stamp in enumerate(stamps[:-1]):
        seconds=max(1/60,stamps[i+1]-stamp)
        lines.extend([f"file 'f{i}.jpg'", "option framerate 60", f"duration {seconds:.6f}"])
    lines.extend([f"file 'f{len(stamps)-1}.jpg'", "option framerate 60"])
    (folder/"frames.txt").write_text("\n".join(lines),encoding="ascii")
    ffmpeg=imageio_ffmpeg.get_ffmpeg_exe()
    command=[ffmpeg,"-loglevel","error","-y","-f","concat","-safe","0","-i","frames.txt",
             "-itsoffset",str(audio_start-stamps[0]),"-i","mix.webm","-r","30","-c:v","libx264",
             "-threads","5","-crf","17","-preset","fast","-pix_fmt","yuv420p","-c:a","aac",
             "-b:a","160k","-movflags","+faststart","-shortest",str(output)]
    subprocess.run(command,check=True,cwd=folder)
    print(output,output.stat().st_size)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--encounters",type=int,choices=[1,4],default=4)
    args=parser.parse_args()
    dest=ROOT/"design"/("rehearsal.mp4" if args.encounters==4 else "taoist.mp4")
    (ROOT/".local").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT/".local") as tmp:
        directory=Path(tmp)
        frames,epoch=record(directory,args.encounters,1280,720)
        mux(directory,dest,frames,epoch)
