"""Run real local inference with a virtual camera. No camera, microphone or personal data."""

from acceptance import wait
from support import Lab

VIRTUAL_CAMERA = r"""
(() => {
  const counters=window.labCamera={requests:[],tracks:[],workers:0,events:[],type:"demo",now:0};
  const clock=performance.now.bind(performance);
  performance.now=()=>clock()+counters.now;
  const NativeWorker=Worker;
  window.Worker=class extends NativeWorker {
    constructor(url) {
      super(url);
      counters.workers++;
      this.addEventListener("message",e=>counters.events.push(e.data));
    }
    terminate(){counters.workers--;super.terminate()}
  };
  const frame=document.createElement("canvas");
  frame.width=640;frame.height=480;
  const ctx=frame.getContext("2d");
  const artwork=new Map();
  counters.draw=async (art,side=0,x=140)=>{
    let img=artwork.get(art);
    if(!img){
      img=new Image();img.src="/assets/hall/art/"+art+".webp";
      await img.decode();
      artwork.set(art,img);
    }
    ctx.fillStyle="#2a3737";ctx.fillRect(0,0,640,480);
    if(side===2)ctx.drawImage(img,0,26,640,428);
    else if(art==="palm")ctx.drawImage(img,x,0,320,480);
    else ctx.drawImage(img,side*img.width/2,0,img.width/2,img.height,x,0,360,480);
    counters.events.length=0;
  };
  navigator.mediaDevices.getUserMedia=async opts=>{
    counters.requests.push(opts);
    if(counters.type==="refuse")throw new DOMException("test","NotAllowedError");
    if(counters.type==="busy")throw new DOMException("test","NotReadableError");
    if(counters.type==="delay")await new Promise(resolve=>counters.grant=resolve);
    const stream=frame.captureStream(15);
    const track=stream.getVideoTracks()[0];
    counters.tracks.push(track);
    const timer=setInterval(()=>{
      if(track.readyState==="ended"){clearInterval(timer);return}
      ctx.fillRect(0,0,1,1);
    },67);
    return stream;
  };
})();
"""


def click(page, *keys):
    for key in keys:
        page.locator(f'[data-g="{key}"]').first.click()


def until(page, predicate):
    # The production CSP deliberately disallows Playwright's eval-based polling.
    wait(lambda: page.evaluate(predicate))


def stopped(page):
    until(page, "!labCamera.workers && labCamera.tracks.every(t=>t.readyState==='ended')")


def camera(lab):
    page = lab.browser.new_page(viewport=dict(width=1366, height=768), has_touch=True)
    errors = []
    forbidden = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    page.on(
        "request",
        lambda r: forbidden.append(r.method)
        if r.method != "GET" or not r.url.startswith(lab.url + "/")
        else None,
    )
    page.set_default_timeout(12000)
    page.add_init_script(VIRTUAL_CAMERA)
    page.goto(lab.url + "/assets/hall/index.html")
    click(page, "studio", "mirror", "consent", "cancel")
    assert page.evaluate("labCamera.requests.length===0")
    for refusal, text in [("refuse", "没有获得"), ("busy", "被占用")]:
        page.evaluate("type=>labCamera.type=type", refusal)
        click(page, "consent", "allow")
        page.get_by_text(text).wait_for()
        stopped(page)
    page.evaluate("labCamera.type='delay'")
    click(page, "consent", "allow", "hospital")
    page.evaluate("labCamera.grant()")
    until(page, "labCamera.tracks.length===1")
    stopped(page)
    print("Opt-in, cancellation, permission denied, busy and late grant PASS")
    page.evaluate("labCamera.type='demo'")
    page.evaluate("labCamera.draw('expression')")
    click(page, "studio", "mirror", "consent", "allow")
    page.wait_for_selector(".g-feed:not([hidden])")
    until(page, "labCamera.events.some(e=>e.smile < .2)")
    page.evaluate("labCamera.draw('expression',1)")
    until(page, "labCamera.events.some(e=>e.smile > .45)")
    assert "本机镜像" in page.locator(".g-caption").inner_text()
    page.evaluate("labCamera.draw('expression',2)")
    until(page, "labCamera.events.some(e=>e.count===2)")
    assert not page.locator(".g-feed").is_visible()
    assert page.evaluate("""() => {
        const c=document.querySelector('.g-feed');
        return !c.getContext('2d').getImageData(0,0,c.width,c.height).data.some(Boolean)
    }""")
    page.evaluate("labCamera.now+=13000")
    stopped(page)
    print("Face model, smile, multi-face blanking, missing-person timeout PASS")
    page.evaluate("labCamera.draw('palm',0,40)")
    click(page, "studio", "light", "consent", "allow")
    page.wait_for_selector(".g-tip:not([hidden])")
    page.evaluate("labCamera.draw('palm',0,280)")
    page.wait_for_selector(".g-reveal button")
    click(page, "stopCamera")
    stopped(page)
    print("Hand model, fingertip and wave PASS")
    page.evaluate("labCamera.draw('palm',0,40)")
    click(page, "studio", "browse", "album:doctors", "consent", "allow")
    until(page, "labCamera.events.some(e=>e.palm>.55)")
    assert page.locator(".g-count").inner_text() == "1 / 4"
    page.evaluate("labCamera.draw('palm',0,280)")
    page.get_by_text("2 / 4", exact=True).wait_for()
    page.wait_for_timeout(1100)
    assert page.locator(".g-count").inner_text() == "2 / 4"
    # Sweep at camera speed. Fetching and decoding a new image on every frame
    # or waiting for five Python round trips can turn a wave into a long hold.
    page.evaluate("""async () => {
        for (const x of [240, 180, 130, 80, 40]) {
            await labCamera.draw('palm', 0, x);
            await new Promise(resolve => setTimeout(resolve, 110));
        }
    }""")
    page.get_by_text("1 / 4", exact=True).wait_for()
    click(page, "nextPage")
    click(page, "readMore")
    stopped(page)
    assert page.locator(".g-detail h1").inner_text() == "整形外科医生"
    print("Hands-free doctor navigation, detail and camera release PASS")
    page.evaluate("labCamera.draw('expression',0)")
    click(page, "studio", "model", "consent", "allow")
    page.get_by_text("跟随中").wait_for()
    page.evaluate("labCamera.draw('nose',0)")
    until(page, "labCamera.events.some(e=>Math.abs(e.yaw)>.18)")
    click(page, "doctors")
    stopped(page)
    print("Head turn and on-leave shutdown PASS")
    page.evaluate("labCamera.draw('expression')")
    click(page, "studio", "mirror", "consent", "allow")
    page.wait_for_selector(".g-feed:not([hidden])")
    for _ in range(4):
        page.evaluate("labCamera.now+=10000")
        page.wait_for_timeout(250)
    page.evaluate("labCamera.now+=51000")
    stopped(page)
    assert page.evaluate("labCamera.requests.every(opts=>opts.audio===false && opts.video)")
    assert not forbidden and not errors, (forbidden, errors)
    print("Absolute timeout, local-only processing, no microphone, no uploads PASS")
    page.close()


if __name__ == "__main__":
    test = Lab(8784)
    try:
        camera(test)
    finally:
        test.close()
