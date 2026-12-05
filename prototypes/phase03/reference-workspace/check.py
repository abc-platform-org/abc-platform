import json,os
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright,expect
base=Path(__file__).resolve().parent/'studio-workspace'
types={'.webp':'image/webp','.css':'text/css','.js':'text/javascript','.html':'text/html'}
with sync_playwright() as p:
 with p.chromium.launch(executable_path=os.getenv('ABC_CHROMIUM'),args=['--no-sandbox','--disable-dev-shm-usage']) as b:
  with b.new_context(accept_downloads=True,viewport={'width':1440,'height':960}) as c:
   external=[]; errors=[]
   def route(r):
    q=urlparse(r.request.url)
    if q.netloc!='abc.test':external.append(q.netloc);r.abort();return
    file=base/(q.path.lstrip('/') or 'index.html')
    if file.is_file() and file.is_relative_to(base) and file.suffix in types:
     r.fulfill(path=file,content_type=types[file.suffix])
    else:r.fulfill(status=404,body='')
   c.route('**/*',route)
   page=c.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
   page.goto('http://abc.test/')
   expect(page.locator('h1')).to_contain_text('استودیوی هوش مصنوعی')
   page.locator('#portrait img').first.evaluate('i=>i.decode()')
   page.locator('#portrait img').last.evaluate('i=>i.decode()')
   page.locator('#split').focus();page.keyboard.press('End')
   expect(page.locator('#split')).to_have_value('100')
   assert page.locator('#portrait').evaluate('x=>x.style.getPropertyValue("--split")')=='100%'
   page.locator('[data-look="2"]').last.click();expect(page.locator('.after')).to_have_attribute('src','assets/w2.webp')
   page.locator('[data-fav="2"]').click();page.locator('[data-filter="fav"]').click();expect(page.locator('.looks article')).to_have_count(1)
   page.locator('[data-act="save"]').first.click();expect(page.locator('#notice')).to_contain_text('رزرو')
   with page.expect_download() as d:page.locator('[data-act=export]').click()
   file=json.loads(Path(d.value.path()).read_text())
   assert file['scope']=='SYNTHETIC_UI_REVIEW_ONLY' and file['booking'] is False and file['approved'] is False
   page.locator('[data-act="role"]').first.click();expect(page.locator('#confirm')).to_be_visible()
   page.locator('[data-act="enter-private"]').click();expect(page.locator('.special')).to_be_visible();expect(page.locator('#portrait')).to_have_count(0)
   page.locator('.special [data-act="role"]').click();expect(page.locator('.special')).to_have_count(0)
   page.locator('[data-cat="nails"]').click();expect(page.locator('#portrait')).to_have_count(0)
   expect(page.locator('main h2').last).to_contain_text('هنوز فعال نیست')
   page.locator('[data-cat="hair"]').last.click()
   page.select_option('#profile','m');expect(page.locator('.after')).to_have_attribute('src','assets/m1.webp')
   for width in (320,390,844,1440):
    page.set_viewport_size({'width':width,'height':940})
    for look in (1,2):
     page.select_option('#lookSelect',str(look))
     assert page.locator('#portrait').evaluate("""p=>{
       const unit=Math.max(p.clientWidth/512,p.clientHeight/342)*1.055;
       const layer=p.querySelector('.after-layer');
       return Math.abs(parseFloat(p.style.getPropertyValue('--fixture-y'))+7*unit)<.1
         && getComputedStyle(layer).clipPath.endsWith('50%)')
         && layer.offsetWidth===p.clientWidth
     }""")
   page.set_viewport_size({'width':390,'height':844})
   page.select_option('#lookSelect','1')
   if os.getenv('ABC_PORTRAIT_SHOT'):page.locator('#portrait').screenshot(path=os.environ['ABC_PORTRAIT_SHOT'])
   page.set_viewport_size({'width':1440,'height':960})
   page.locator('[data-act="lang"]').click();expect(page.locator('html')).to_have_attribute('dir','ltr');expect(page.locator('h1')).to_contain_text('AI Studio')
   page.locator('[data-act="lang"]').click()
   page.locator('[data-nav="home"]').first.click();expect(page.locator('.metric-grid article')).to_have_count(5)
   expect(page.locator('.hero .mini')).to_contain_text('ساختگی')
   page.locator('[data-nav="pos"]').first.click();expect(page.locator('.unavailable')).to_contain_text('متصل نیست')
   # Fragment navigation must not reload the document (including browser history).
   page.evaluate("window.sameDocument = true")
   def set_hash(value):page.evaluate("value=>location.hash=value",value)
   set_hash('#en')
   expect(page.locator('h1')).to_contain_text('AI Studio')
   expect(page.locator('html')).to_have_attribute('dir','ltr')
   expect(page.locator('#profile')).to_have_value('m')
   page.locator('[data-act="role"]').first.click()
   page.locator('[data-act="enter-private"]').click()
   expect(page.locator('.special')).to_be_visible()
   set_hash('#home')
   expect(page.locator('.metric-grid article')).to_have_count(5)
   expect(page.locator('html')).to_have_attribute('dir','rtl')
   set_hash('#men')
   expect(page.locator('#profile')).to_have_value('m')
   expect(page.locator('.special')).to_have_count(0)
   page.go_back();expect(page.locator('.metric-grid article')).to_have_count(5)
   page.go_back();expect(page.locator('html')).to_have_attribute('dir','ltr')
   page.go_forward();expect(page.locator('.metric-grid article')).to_have_count(5)
   set_hash('');expect(page.locator('#profile')).to_have_value('w')
   assert page.evaluate('window.sameDocument === true')
   direct=c.new_page();direct.goto('http://abc.test/#en')
   expect(direct.locator('#profile')).to_have_value('m')
   expect(direct.locator('html')).to_have_attribute('dir','ltr')
   direct.close()
   for size in (320,390,844,1440):
    page.set_viewport_size({'width':size,'height':940})
    set_hash('#home');expect(page.locator('.metric-grid article')).to_have_count(5)
    assert page.evaluate('document.documentElement.scrollWidth===document.documentElement.clientWidth'),('home',size)
    set_hash('');expect(page.locator('#profile')).to_have_value('w')
    assert page.evaluate('document.documentElement.scrollWidth===document.documentElement.clientWidth'),('studio',size)
   assert not external and not errors,(external,errors)
   if os.getenv('ABC_CAPTURE')=='1':
    page.goto('http://abc.test/');page.reload();page.screenshot(path='/tmp/abc-reference/desktop.png',full_page=True)
    page.locator('[data-nav="home"]').first.click();page.screenshot(path='/tmp/abc-reference/home.png',full_page=True)
    page.set_viewport_size({'width':390,'height':844});page.locator('[data-nav="studio"]').first.click();page.screenshot(path='/tmp/abc-reference/phone.png',full_page=True)
   print(json.dumps({'browser':b.version,'refs':['FA studio','EN studio','FA salon home'],'compare_gallery_favorites_download_roles_rtl_dashboard_mobile':'PASS','widths':[320,390,844,1440],'same_tab_and_history':'PASS','external_requests':len(external)}))
