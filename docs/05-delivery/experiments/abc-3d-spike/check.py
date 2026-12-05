from pathlib import Path
from io import BytesIO
import hashlib
import json
import os
from PIL import Image
from playwright.sync_api import sync_playwright,expect
D=Path(__file__).resolve().parent/'studio-3d'
V=['front','side','back']
allowed={'index.html':'text/html', 'studio.js':'text/javascript', 'studio.css':'text/css', **{v+'.webp':'image/webp' for v in V}}
with sync_playwright() as p:
 with p.chromium.launch(executable_path=os.getenv('ABC_CHROMIUM') or None, args=['--no-sandbox','--disable-dev-shm-usage','--use-angle=swiftshader','--enable-unsafe-swiftshader']) as b:
  ext=[]
  def mount(c):
   def route(r):
    from urllib.parse import urlparse
    q=urlparse(r.request.url); f=q.path.split('/')[-1] or 'index.html'
    if q.netloc=='abc.test' and f in allowed and (D/f).is_file():r.fulfill(path=D/f,content_type=allowed[f])
    else:
     if q.netloc!='abc.test': ext.append(r.request.url)
     r.abort()
   c.route('**/*',route)
  with b.new_context(viewport={'width':500,'height':900},device_scale_factor=1) as c:
   mount(c);page=c.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   hashes=[]
   for v in V:
    page.goto('http://abc.test/?view='+v)
    expect(page.locator('#sculpt')).to_be_visible(timeout=7000)
    expect(page.locator('button[data-view='+v+']')).to_have_attribute('aria-pressed','true')
    page.locator('.stage-tags').evaluate('e => e.hidden=true')
    buf=page.locator('#sculpt').screenshot(animations='disabled')
    page.locator('.stage-tags').evaluate('e => e.hidden=false')
    hashes.append(hashlib.sha256(buf).hexdigest())
    if os.getenv('ABC_CAPTURE')=='1': Image.open(BytesIO(buf)).convert('RGB').save(D/(v+'.webp'),quality=85,method=6)
   assert len(set(hashes))==3
   triangles=int(page.locator('#sculpt').get_attribute('data-triangles'));assert 9000<triangles<60000
   for w in (320,390,844,1440):
    page.set_viewport_size({'width':w,'height':900})
    assert page.evaluate('document.documentElement.scrollWidth === document.documentElement.clientWidth')
    assert min(x.bounding_box()['height'] for x in page.locator('.views button').all())>=44
   page.set_viewport_size({'width':390,'height':844})
   page.locator('[data-view=front]').focus();page.keyboard.press('Enter')
   expect(page.locator('#labels')).to_have_text('روبه‌رو')
   page.locator('#compare').click();expect(page.locator('#compare')).to_have_attribute('aria-pressed','true')
   expect(page.locator('#labels')).to_have_text('روبه‌رو و پشت')
   page.locator('#compare').click(); expect(page.locator('#compare')).to_have_attribute('aria-pressed','false')
   canvas=page.locator('#sculpt'); x=canvas.bounding_box(); page.mouse.move(x['x']+x['width']/2,x['y']+x['height']/2)
   page.mouse.down();page.mouse.move(x['x']+x['width']/2+45,x['y']+x['height']/2,steps=5);page.mouse.up()
   expect(page.locator('#labels')).to_have_text('زاویهٔ آزاد')
   page.locator('#switch').click();expect(page.locator('#stills')).to_be_visible();expect(canvas).to_be_hidden()
   page.locator('#compare').click();expect(page.locator('#still-b')).to_be_visible()
   page.locator("#still-a").evaluate("i => i.decode()"); page.locator("#still-b").evaluate("i => i.decode()")
   page.locator('#switch').click();expect(canvas).to_be_visible()
   page.evaluate("""() => {const ext=document.querySelector('canvas').getContext('webgl').getExtension('WEBGL_lose_context'); if(ext) ext.loseContext();}""")
   expect(page.locator('#stills')).to_be_visible()
   assert not errors, errors
  with b.new_context(java_script_enabled=False,viewport={'width':390,'height':844}) as c:
   mount(c);q=c.new_page();q.goto('http://abc.test/')
   expect(q.locator('#still-a')).to_be_visible()
   assert q.locator('#still-a').evaluate('i => i.complete && i.naturalWidth>0')
  assert not ext,ext
  print(json.dumps({'browser':b.version,'triangles':triangles,'unique_angles':len(set(hashes)),'webp_sizes':{v:(D/(v+'.webp')).stat().st_size for v in V},'keyboard_rotation_comparison_2d_context_loss_nojs':'PASS','widths':[320,390,844,1440],'external_requests':len(ext)}))
