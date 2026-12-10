"""Execute the shipped inline application with deterministic DOM/network/timer stubs.

No HTTP server or browser profile is needed. These are behavioral JS tests, not a
substitute for testing native details disclosure or layout in a real browser.
"""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r'''
const assert = require('node:assert/strict');
const vm = require('node:vm');
const elements = new Map(), timers = new Map(), requests = [];
let nextTimer = 1, favChip;
class Element {
  constructor(id) { this.id=id; this.value=''; this.dataset={}; this.listeners={};
    this.style={}; this.hidden=id==='palette'; this.attributes={}; this._html='';
    this.classList={toggle(){},add(){},remove(){}}; }
  addEventListener(type, fn) { (this.listeners[type] ||= []).push(fn); }
  dispatch(type, event={}) { for (const fn of this.listeners[type] || []) fn(event); }
  setAttribute(key,value) { this.attributes[key]=value; }
  get innerHTML() { return this._html; }
  set innerHTML(value) {
    this._html=value;
    if (this.id==='chips' && value.includes('data-fav="1"')) {
      favChip = new Element('fav-chip'); favChip.dataset={fav:'1'};
      favChip.closest=s=>s==='#chips'||s==='.chip'?favChip:null;
    }
    if (this.id==='results') {
      for (const id of ['load-retry','empty-clear']) {
        if (value.includes('id="'+id+'"')) elements.set(id,new Element(id));
        else elements.delete(id);
      }
    }
  }
  focus() { document.activeElement=this; }
  getBoundingClientRect() { return {bottom:1000}; }
  querySelector() { return new Element('child'); }
  querySelectorAll() { return []; }
}
const get=id=>elements.get(id) || null;
for (const id of ['search','f-monetization','f-attribution','f-signup','f-cc0',
  'chips','bento','status','results','results-heading','notes-list','notes-count',
  'tagline','stats','lang-btn','clear','share','view-table','view-grid','pal-input',
  'pal-hint','pal-list','palette','footer-text','theme-btn','sort','pal-open',
  'to-top','ctl-sentinel']) elements.set(id,new Element(id));
const document={body:new Element('body'),documentElement:{dataset:{theme:'dark'}},
  getElementById:get,querySelectorAll:()=>[],addEventListener(){},
  querySelector:s=>s==="#chips [data-fav='1']"?favChip:s==='.controls-wrap'?new Element('controls'):null};
document.activeElement=document.body;
const windowEvents={};
const window={matchMedia:()=>({matches:false,addEventListener(){}}),
  addEventListener(type,fn){windowEvents[type]=fn;},scrollTo(){},innerWidth:1200};
const context={document,window,navigator:{language:'en'},URL,console,
  localStorage:{getItem(){return null;},setItem(){}},
  location:{hash:'',pathname:'/',search:''},history:{replaceState(){}},
  setTimeout(fn){const id=nextTimer++;timers.set(id,fn);return id;},
  clearTimeout(id){timers.delete(id);},
  fetch(path){return new Promise((resolve,reject)=>requests.push({path,resolve,reject}));}};
vm.createContext(context);
const run=code=>vm.runInContext(code,context);
const flushTimers=()=>{const pending=[...timers.values()];timers.clear();pending.forEach(fn=>fn());};
const drain=async()=>{for(let i=0;i<12;i++) await new Promise(resolve=>setImmediate(resolve));};
const respond=(path,data,status=200)=>{
  const i=requests.findIndex(r=>r.path===path);assert.notEqual(i,-1,path);
  const req=requests.splice(i,1)[0];req.resolve({ok:status===200,status,json:async()=>data});};
const entry={name:'Example',url:'https://example.org/',description:'Asset',license:'CC BY',
  license_family:'cc-by',attribution:'required',monetization:'conditional',signup:'not-required',
  notes:'Only video use <with> credit',notes_zh:'仅限视频使用，须署名',
  license_checked:'2026-01-01',license_source:'https://example.org/terms?x=1&y=2'};
const category={slug:'music',category:'Music',description:'Audio',entries:[entry]};
const loaded=async()=>{respond('data/all.json',{categories:[category]});await drain();};
'''


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to execute the inline application")
class SiteInteractionTests(unittest.TestCase):
    def execute(self, assertions):
        html = (ROOT / "site/index.html").read_text(encoding="utf-8")
        application = html.rsplit('<script>', 1)[1].split('</script>', 1)[0]
        import json
        script = HARNESS + '\nrun(' + json.dumps(application) + ');\n'
        script += '(async()=>{\n' + assertions + '\n})().catch(err=>{console.error(err);process.exitCode=1;});'
        result = subprocess.run([shutil.which("node"), "-e", script],
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_reset_and_hash_navigation_cancel_pending_search(self):
        self.execute(r'''
assert.equal(run('loadState'),'loading'); // boot readHash must not hit a timer TDZ
await loaded();
get('search').value='old';get('search').dispatch('input',{target:get('search')});
get('clear').dispatch('click');flushTimers();
assert.equal(run('q'),'');assert.equal(get('search').value,'');
get('search').value='stale';get('search').dispatch('input',{target:get('search')});
context.location.hash='#cat=music&mon=1';windowEvents.hashchange();flushTimers();
assert.equal(run('q'),'');assert.equal(run('activeSlug'),'music');
assert.equal(run('state.monetization'),true);assert.equal(get('search').value,'');
''')

    def test_error_survives_rerender_and_explicit_retry_recovers(self):
        self.execute(r'''
respond('data/all.json',{},404);await drain();respond('data/manifest.json',{},503);await drain();
assert.equal(run('loadState'),'error');assert.match(get('results').innerHTML,/503/);
get('theme-btn').dispatch('click');get('lang-btn').dispatch('click');
get('view-grid').dispatch('click');
assert.equal(run('loadState'),'error');assert.match(get('results').innerHTML,/503/);
assert.match(get('results').innerHTML,/href="all.html"/);
assert.match(get('results').innerHTML,/重新加载/);
get('load-retry').dispatch('click');assert.equal(run('loadState'),'loading');
assert.equal(requests.filter(r=>r.path==='data/all.json').length,1);
await loaded();assert.equal(run('loadState'),'loaded');assert.match(get('results').innerHTML,/Example/);
''')

    def test_manifest_fallback_and_loaded_empty_directory(self):
        self.execute(r'''
respond('data/all.json',{},404);await drain();respond('data/manifest.json',[{slug:'music'}]);await drain();
respond('data/music.json',category);await drain();
assert.equal(run('loadState'),'loaded');assert.match(get('results').innerHTML,/Example/);
run('CATS=[]; render()');assert.match(get('results').innerHTML,/Nothing matches/);
assert.doesNotMatch(get('results').innerHTML,/class="loading"/);
''')

    def test_favorite_filter_restores_focus_and_announces_pressed_state(self):
        self.execute(r'''
await loaded();const original=favChip;original.focus();
get('chips').dispatch('click',{target:original});
assert.notEqual(favChip,original);assert.equal(document.activeElement,favChip);
assert.match(get('chips').innerHTML,/data-fav="1" type="button" aria-pressed="true"/);
get('chips').dispatch('click',{target:favChip});assert.equal(document.activeElement,favChip);
assert.equal(run('favOnly'),false);
''')

    def test_bilingual_renderers_show_conditions_and_recorded_provenance(self):
        self.execute(r'''
await loaded();
for (const lang of ['en','zh']) {
  run('LANG='+JSON.stringify(lang));
  for (const renderer of ['renderTable','renderGrid']) {
    const html=run(renderer+'([{c:CATS[0],list:CATS[0].entries}],false)');
    assert.match(html,/<time datetime="2026-01-01">2026-01-01<\/time>/);
    assert.match(html,/href="https:\/\/example.org\/terms\?x=1&amp;y=2"/);
    assert.ok(html.includes(lang==='en'?'License checked:':'许可核验日期：'));
    assert.ok(html.includes(lang==='en'?'Only video use &lt;with&gt; credit':'仅限视频使用，须署名'));
    if (renderer==='renderTable') {assert.match(html,/<details class="entry-details"><summary>/);assert.doesNotMatch(html,/class="c-note"/);}
  }
}
''')

    def test_unpaired_date_does_not_claim_a_recorded_check(self):
        self.execute(r'''
await loaded();run('delete CATS[0].entries[0].license_source');
for (const lang of ['en','zh']) {
  run('LANG='+JSON.stringify(lang));
  const html=run('licenseAuditHtml(CATS[0].entries[0])');
  assert.ok(html.includes(lang==='en'?'License check not recorded':'未记录许可核验'));
  assert.doesNotMatch(html,/<time/);
}
''')

    def test_missing_provenance_is_not_invented_and_copy_does_not_overclaim(self):
        self.execute(r'''
await loaded();run('delete CATS[0].entries[0].license_checked; delete CATS[0].entries[0].license_source');
for (const lang of ['en','zh']) {
  run('LANG='+JSON.stringify(lang));run('render()');
  for (const renderer of ['renderTable','renderGrid']) {
    const html=run(renderer+'([{c:CATS[0],list:CATS[0].entries}],false)');
    assert.ok(html.includes(lang==='en'?'License check not recorded':'未记录许可核验'));
    assert.doesNotMatch(html,/<time|example.org\/terms/);
  }
}
assert.doesNotMatch(document.title,/license-verified/i);
run('LANG="en"; render()');assert.match(get('stats').innerHTML,/links checked weekly/);
''')
