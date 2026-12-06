import {readFileSync} from 'node:fs';
import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';

const read = (name) => readFileSync(new URL('../studio-workspace/'+name, import.meta.url), 'utf8');
const html = read('index.html');
const js = read('studio.js');
const fixture = read('fixture-pulse.js');

function renderHome({load=true, changeLanguage=false, corrupt=false}={}) {
  const events={};
  const app={innerHTML:'', addEventListener:(key,fn)=>events[key]=fn};
  const notice={};
  const doc={documentElement:{}, querySelector:(key)=>({'#app':app,'#notice':notice}[key]??null)};
  const env=vm.createContext({document:doc, window:{scrollTo(){},addEventListener(){}},location:{hash:'#home'}});
  if(load)vm.runInContext(fixture,env);
  if(corrupt)vm.runInContext('ABC_FIXTURE_PULSE={...ABC_FIXTURE_PULSE,online:true}',env);
  vm.runInContext(js,env);
  if(changeLanguage)events.click({target:{closest:()=>({dataset:{act:'lang'}})}});
  return {view:app.innerHTML,dir:doc.documentElement.dir};
}

function metric(view,name) {
  const m=view.match(new RegExp('data-pulse="'+name+'"[^>]*>.*?<b dir="ltr">([^<]*)<'));
  assert.ok(m);
  return m[1];
}

test('loads the generated evidence before the studio script without enabling network', () => {
  assert.ok(html.indexOf('src="fixture-pulse.js') < html.indexOf('src="studio.js'));
  assert.ok(html.indexOf('src="fixture-pulse.js') >= 0);
  assert.match(html, /connect-src 'none'/);
});

test('Home renders the fixture totals in Persian RTL and identifies real revenue as unavailable', () => {
  const {view,dir}=renderHome();
  assert.equal(dir,'rtl');
  assert.equal(metric(view,'appointments'),new Intl.NumberFormat('fa-IR').format(1));
  assert.equal(metric(view,'fixture-net'),new Intl.NumberFormat('fa-IR').format(22000));
  assert.equal(metric(view,'period-revenue'),'—');
  assert.match(view,/رسیدهای ساختگی/);
  assert.doesNotMatch(view,/4,850|82%|€|fixture:c1/);
});

test('English LTR preserves the same amounts and explicitly identifies test units', () => {
  const {view,dir}=renderHome({changeLanguage:true});
  assert.equal(dir,'ltr');
  assert.equal(metric(view,'notices'),'4');
  assert.equal(metric(view,'low-stock'),'1');
  assert.match(view,/XTS minor units/);
  assert.match(view,/real settlement is unavailable/);
});

test('missing or rejected evidence never falls back to example figures', () => {
  for(const config of [{load:false},{corrupt:true}]){
    const {view}=renderHome(config);
    for(const key of ['fixture-net','appointments','notices','low-stock','period-revenue'])
      assert.equal(metric(view,key),'—');
    assert.match(view,/شاهد آزمایشی پیدا نشد/);
  }
});
