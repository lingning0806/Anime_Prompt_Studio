// Run with node scripts/test_p1_ui.cjs. Executes selected UI handlers against in-memory fixtures.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const path = require('node:path');
const read = name => fs.readFileSync(path.join(__dirname, '../studio_web', name), 'utf8');
const wb = read('workbench.html'), gallery = read('gallery.html');
for (const html of [wb, gallery]) {
  for (const m of html.matchAll(/<script>([\s\S]*?)<\/script>/g)) new vm.Script(m[1]);
}
new vm.Script(read('static/store.js'));
for (const file of ['creator','comic','duo_editor','recipe_capture','i18n'])
  new vm.Script(read('static/'+file+'.js'), {filename:file+'.js'});
function section(source, start, end) {
  const i = source.indexOf(start), j = source.indexOf(end, i);
  assert(i >= 0 && j > i, start);
  return source.slice(i, j);
}
const markdown = vm.runInNewContext(
  section(read('static/store.js'), 'function _escapeSafeHtml', 'function _pickFeaturedAnnouncement')
    + '\n_renderSafeMarkdown');
const notes = '## 简体中文\n甲\n## English\nBravo\n## 日本語\n丙\n### Release Packages & SHA-256 Checksums\nHASH';
for (const [language, expected] of [['zh','甲'],['en','Bravo'],['ja','丙']]) {
  const rendered = markdown(notes, language);
  assert(rendered.includes('HASH'));
  for (const s of ['甲','Bravo','丙']) assert.equal(rendered.includes(s), s === expected);
}
const fields = {};
const document = {getElementById: id => fields[id] ??= {style:{}, options:[], value:''}};
const noop = () => {};
async function run() {
  const state = {personMode:'duo', charMode:'a', secondCharMode:'b', regionalAxis:'tb', regionalPct:70};
  const w = vm.createContext({
    document, StudioStore:{get:()=>state, set:obj=>Object.assign(state,obj)},
    CHAR_LABELS:{}, _LEGACY_DUO_MAP:{}, _cleanLabel:String, _buildCurrentLoadoutSummary:noop,
    showToast:noop, renderFullPresetsModal:noop, _ensureAllPresetLibs:noop,
    _resolveLiveWardrobeMap:noop, _resolveLivePosesMap:noop, _resolveLiveScene:noop,
    _resolveLiveStyle:()=>({}), setRenderSize:noop, setRenderQuality:noop, _syncCnPanelOpen:noop,
    syncCharUI:noop, _syncContentFilterUI:noop, _syncPersonModeUI:noop, renderLoadoutStrip:noop,
    instantAssemble:noop, closeFullPresetsModal:noop
  });
  vm.runInContext(section(wb,'function splitPctValue','async function setSecondCharSide') +
    section(wb,'function saveFullLoadoutPreset','async function _ensureAllPresetLibs') +
    section(wb,'async function applyFullLoadoutPreset','function deleteFullLoadoutPreset'), w);
  const anchors = section(read('static/store.js'), '  orientDuoAnchors(', '  getSecondCharSide()');
  w.StudioStore.orientDuoAnchors = vm.runInContext('({' + anchors + '}).orientDuoAnchors', w);
  const orient = text => w.StudioStore.orientDuoAnchors(text);
  const lr = 'girl on left, boy on right, lights on right, (girl on left:1.2)';
  const tb = 'girl at top, boy at bottom, lights on right, (girl on left:1.2)';
  assert.equal(orient(lr),tb);
  state.dualRegionalSplit = false;
  assert.equal(orient(tb),lr);
  state.dualRegionalSplit = true;
  state.duoLayout={boxes:[[0,0,40,90],[50,0,50,90]],weights:[.64,.55],refine:'secondary'};
  w.saveFullLoadoutPreset();
  state.duoLayout=null;
  state.regionalAxis = 'lr';
  state.regionalPct = 30;
  await w.applyFullLoadoutPreset(state.customFullPresets[0].id);
  assert.equal(state.regionalPct,70);
  assert.equal(state.duoLayout.weights[1],.55);
  assert.equal(state.duoLayout.refine,'secondary');
  assert.equal(state.regionalAxis,'tb');
  state.customFullPresets.push({id:'legacy', charMode:'a'});
  await w.applyFullLoadoutPreset('legacy');
  assert.equal(state.regionalPct,50);
  assert.equal(state.duoLayout,null);
  assert.equal(state.regionalAxis,'lr');
  const first = {filename:'a.png', upscaleSize:[40,80]};
  let posts = 0;
  const g = vm.createContext({document, URLSearchParams, showToast:noop, setTimeout:fn=>fn(),
    visibleItems:[first, {filename:'b.png'}], modalIndex:0,
    fetch:async (url, opts) => {
      if (opts.method === 'POST') {
        posts++;
        assert.equal(JSON.parse(opts.body).filename,'a.png');
        return {json:()=>({prompt_id:'test',size:[40,80]})};
      }
      return {json:()=>posts === 1 ? {error:'failed'} :
        {done:true, images:[{filename:'new.png', type:'output'}]}};
    }});
  vm.runInContext(section(gallery,'function itemKey','function switchGalleryTab') +
    section(gallery,'const upscaleJobs','async function openModalAt'),g);
  g.syncUpscale(g.visibleItems[1]);
  await Promise.all([g.upscaleCurrent(),g.upscaleCurrent()]);
  assert.equal(posts,1);
  assert.equal(fields.upscaleBtn.textContent,'重试放大');
  const retry = g.upscaleCurrent();
  g.modalIndex = 1;
  g.syncUpscale(g.visibleItems[1]);
  await retry;
  assert.equal(fields.upscalePanel.style.display,'none');
  g.modalIndex = 0;
  g.syncUpscale(first);
  assert.equal(posts,2);
  assert.match(fields.upscaleResult.href,/new.png/);
  console.log('UI handlers passed: preset restore, legacy defaults, duplicate submit, retry, navigation, result link');
}
run().catch(e=>{ console.error(e); process.exitCode=1; });
