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
   page.locator('[data-act="lang"]').click();expect(page.locator('html')).to_have_attribute('dir','ltr');expect(page.locator('h1')).to_contain_text('AI Studio')
   page.locator('[data-act="lang"]').click()
   page.locator('[data-nav="home"]').first.click();expect(page.locator('.metric-grid article')).to_have_count(5)
   expect(page.locator('.hero .mini')).to_contain_text('ساختگی')
   page.locator('[data-nav="pos"]').first.click();expect(page.locator('.unavailable')).to_contain_text('متصل نیست')
   for size in (320,390,844,1440):
    page.set_viewport_size({'width':size,'height':940})
    page.goto('http://abc.test/#home');page.reload()
    assert page.evaluate('document.documentElement.scrollWidth===document.documentElement.clientWidth'),('home',size)
    page.locator('[data-nav="studio"]').first.click()
    assert page.evaluate('document.documentElement.scrollWidth===document.documentElement.clientWidth'),('studio',size)
   assert not external and not errors,(external,errors)
   if os.getenv('ABC_CAPTURE')=='1':
    page.goto('http://abc.test/');page.reload();page.screenshot(path='/tmp/abc-reference/desktop.png',full_page=True)
    page.locator('[data-nav="home"]').first.click();page.screenshot(path='/tmp/abc-reference/home.png',full_page=True)
    page.set_viewport_size({'width':390,'height':844});page.locator('[data-nav="studio"]').first.click();page.screenshot(path='/tmp/abc-reference/phone.png',full_page=True)
   print(json.dumps({'browser':b.version,'refs':['FA studio','EN studio','FA salon home'],'compare_gallery_favorites_download_roles_rtl_dashboard_mobile':'PASS','widths':[320,390,844,1440],'external_requests':len(external)}))
