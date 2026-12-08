const {openAnimationSetup} = require('./open-animation-setup.cjs');
// Source renderer + real backend, parsers and persistent queue catalog.
// Assets are generated fixtures. Successful file export and rig bridge responses
// are simulated, including an unavailable destination response. This
// test does not create a Cinema 4D document or contact the user's bridge.
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const {spawn, spawnSync} = require('node:child_process');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');

const project = path.resolve(__dirname, '..');
const scratch = fs.mkdtempSync(path.resolve(project, '../preview-build/export-queue-ui-'));
const assets = path.join(scratch, 'Exports with spaces 日本語');
const profile = path.join(scratch, 'Profile');
const output = path.join(scratch, 'Saved animations 日本語');
const bridge = path.join(scratch, 'Disconnected Cinema bridge');
const entity = path.join(assets, 'Gameplay1P.owentity');
const armsA = path.join(assets, 'Animations', 'Arms_A.owanimclip');
const armsB = path.join(assets, 'Animations', 'Arms_B.owanimclip');
const gun = path.join(assets, 'Animations', 'Gun.owanimclip');
const python = process.env.WHITEHOUND_TEST_PYTHON || 'python';
const fixtureScript = path.join(scratch, 'make_fixture.py');
fs.writeFileSync(fixtureScript, `import sys
from pathlib import Path
sys.path[:0] = [str(Path(sys.argv[1]) / 'tests'), sys.argv[1]]
from test_formats import model_bytes, entity_bytes, clip_bytes
root = Path(sys.argv[2])
def write(name, data):
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
write('Arms.owmdl', model_bytes(name='Arms'))
write('Gun.owmdl', model_bytes(name='Gun', bones=[('bone_0010', -1, (0, 0, 0), (0, 0, 0)), ('bone_0011', 0, (0, 1, 0), (0, 0, 0))]))
write('Gameplay1P.owentity', entity_bytes(name='Gameplay1P', model='Arms.owmdl', children=[('Gun.owentity', 'bone_0002')], relative='.'))
write('Gun.owentity', entity_bytes(name='Gun', model='Gun.owmdl', relative='.'))
write('Animations/Arms_A.owanimclip', clip_bytes())
write('Animations/Arms_B.owanimclip', clip_bytes(bones=[('bone_0002', [(0, [(0, (0, 2, 0)), (30, (0, 7, 0))])])]))
write('Animations/Gun.owanimclip', clip_bytes(bones=[('bone_0011', [(0, [(0, (0, 1, 0)), (90, (0, 3, 0))])])], fps=60, duration=91))
`);
const fixture = spawnSync(python, [fixtureScript, project, assets], {encoding:'utf8', windowsHide:true});
assert.equal(fixture.status, 0, fixture.stderr || fixture.stdout);
fs.mkdirSync(output);
fs.mkdirSync(bridge);
function filesBelow(folder) {
  if (!fs.existsSync(folder)) return [];
  return fs.readdirSync(folder, {withFileTypes:true}).flatMap(entry => {
    const file = path.join(folder, entry.name);
    return entry.isDirectory() ? filesBelow(file) : [file];
  });
}
const sourceHashes = () => Object.fromEntries(filesBelow(assets).map(file =>
  [file, crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex')]));
const originals = sourceHashes();
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
async function until(check, description, timeout = 30000) {
  const end = Date.now() + timeout;
  while (Date.now() < end) { if (await check()) return; await pause(40); }
  throw new Error('Timed out: ' + description);
}
let server, browser, serverLog = '', releaseRig, releaseRename, releaseModel;
const errors = [], saveRequests = [], runRequests = [], modelRequests = [], legacyExportRequests = [];
const report = {passed:false, scratch, syntheticAssets:true, realBackend:true,
  realQueuePersistence:true, mockedNativeSuccesses:4, nativeC4DRoundTrip:false};
async function startBackend() {
  server = spawn(python, [path.join(project, 'app.py'), '--serve', '--port', '0', '--data-dir', profile], {
    cwd:project, windowsHide:true, stdio:['ignore','pipe','pipe'],
    env:{...process.env, PYTHONDONTWRITEBYTECODE:'1', WHITEHOUND_C4D_QUEUE:bridge},
  });
  let launchLog = '';
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error('Backend startup: ' + launchLog)), 15000);
    server.once('error', error => {clearTimeout(timer); reject(error);});
    server.stderr.on('data', chunk => {serverLog += chunk; launchLog += chunk;});
    server.stdout.on('data', chunk => {
      serverLog += chunk; launchLog += chunk;
      const address = launchLog.match(/http:\/\/127\.0\.0\.1:\d+/);
      if (address) {clearTimeout(timer); resolve(address[0]);}
    });
  });
}
async function stopBackend() {
  if (!server || server.exitCode !== null) return;
  const owned = server;
  await new Promise(resolve => {owned.once('exit', resolve); owned.kill();});
  server = null;
}

(async () => {
  let address = await startBackend();
  browser = await chromium.launch({headless:true, args:['--enable-unsafe-swiftshader']});
  const page = await browser.newPage({viewport:{width:1540,height:980}});
  page.setDefaultTimeout(30000);
  page.on('pageerror', error => errors.push(error.message));
  page.on('request', request => {
    if (request.url().endsWith('/api/export_queue_save')) saveRequests.push(request.postDataJSON());
    if (/\/api\/export_animation(?:_set)?$/.test(request.url())) legacyExportRequests.push(request.postDataJSON());
  });
  const modelWarnings = ['Test material shader is approximated.', 'Test unsupported texture binding was omitted.'];
  await page.route('**/api/export_model', async route => {
    const args = route.request().postDataJSON(); modelRequests.push(args);
    await new Promise(resolve => {releaseModel = resolve;});
    const destination = path.join(args[2], args[1] + '.c4d');
    await route.fulfill({json:{ok:true,data:{path:destination,c4dPath:destination,
      name:path.basename(destination),files:[destination],warnings:modelRequests.length === 1 ? modelWarnings : [],assignments:[]}}});
  });
  await page.route('**/api/export_queue_run', async route => {
    runRequests.push(route.request().postDataJSON());
    await route.fulfill({json:{ok:false,error:'Per-animation file export must not be called by the unified Export Manager.'}});
  });
  const ready = () => page.waitForFunction(() => !document.querySelector('#scan-root').disabled
    && /^(Ready\.|Library restored)/.test(document.querySelector('#status-text').textContent));
  const getQueue = async () => {
    const result = await page.evaluate(() => window.pywebview.api.bootstrap());
    assert.equal(result.ok, true); return result.data.exportQueue;
  };
  const queueRow = id => page.locator(`.export-queue-row[data-export-id="${id}"]`);
  const selection = id => queueRow(id).locator('input.export-queue-check');
  const openDialog = async () => {
    await page.locator('#fbx-options-button').click();
    assert.equal(await page.locator('#export-menu').evaluate(dialog => dialog.open), true);
  };
  const closeDialog = () => page.locator('#close-export-menu').click();
  const choose = async (source, modelId) => {
    await openAnimationSetup(page);
    await page.locator('#rig-select').selectOption(modelId);
    await page.locator('#clip-search').fill(path.basename(source, '.owanimclip'));
    await page.locator('.clip-row').first().click();
    await page.waitForFunction(({source, modelId}) => window.qaViewport.assignments.some(entry =>
      entry.modelId === modelId && entry.clip.path === source) && document.querySelector('#viewport-loading').hidden,
    {source, modelId});
    if (await page.locator('#play-pause').getAttribute('aria-label') === 'Pause') await page.locator('#play-pause').click();
  };
  const add = async (name, count) => {
    await openAnimationSetup(page);
    await page.locator('#animation-set-name').fill(name);
    await page.locator('#export-animation-set').click();
    await page.waitForFunction(() => !document.querySelector('#export-animation-set').disabled
      && document.querySelector('#animation-set-export-status').textContent.startsWith('Added to export list'));
    const entries = await getQueue(); assert.equal(entries.length, count);
    assert.equal(await page.locator('#animation-set-name').inputValue(), '', 'Adding resets the nickname field without an entity prefix.');
    assert.equal(saveRequests.at(-1)[0].motionClipName, name, 'The captured API payload retains the exact nickname.');
    assert.equal(entries.at(-1).motionClipName, name, 'The persisted nickname is independent of the generated export filename.');
    assert.equal(runRequests.length, 0, 'Adding a snapshot does not launch native export.');
    return entries.at(-1);
  };

  await page.goto(address); await ready();
  assert.deepEqual(await page.evaluate(() => ['export_queue_save','export_queue_remove','export_queue_run']
    .map(method => typeof window.pywebview.api[method])), ['function','function','function']);
  assert.equal(await page.locator('#track-count-filter, #track-groups, #export-clip, #export-c4d, #clip-name, .annotation-fields, .source-bar .output-control').count(), 0);
  assert.equal(await page.locator('.library-search-control #clip-search').count(), 1);
  assert.equal(await page.locator('.library-search-control #clip-sort').count(), 1, 'Search and sort occupy one shared control group.');
  assert.equal(await page.locator('#export-menu #output-path').count(), 1, 'Animation output path belongs to the export dialog.');
  assert.equal(await page.locator('#toolchain-directories').isVisible(), false);
  assert.deepEqual(await getQueue(), []);
  await openDialog();
  assert.equal(await page.locator('#export-model-only').isDisabled(), true, 'Rest-pose export needs a loaded model, not a queue entry.');
  await closeDialog();
  await page.locator('#root-path').fill(assets); await page.locator('#scan-root').click();
  await page.waitForFunction(() => document.querySelector('#clip-count').textContent === '3');
  await page.evaluate(async () => {
    const {PreviewViewport} = await import('./viewer.js');
    const load = PreviewViewport.prototype.loadAsset;
    PreviewViewport.prototype.loadAsset = function(...args) {window.qaViewport = this; return load.apply(this,args);};
  });
  await page.locator('#entity-select').selectOption(entity); await page.locator('#load-entity').click();
  await page.waitForFunction(() => window.qaViewport?.models.length === 2 && document.querySelector('#viewport-loading').hidden);
  assert.equal(await page.locator('#animation-set-name').inputValue(), '', 'Loading an entity starts with a blank nickname.');
  assert.equal(await page.locator('#animation-set-name').getAttribute('placeholder'), 'Animation nickname');
  await openDialog();
  assert.equal(await page.locator('#export-model-only').isEnabled(), true);
  assert.equal(await page.locator('#create-stager-rig').isDisabled(), true);
  assert.equal(await page.locator('#export-model-name').innerText(), 'Gameplay1P_model.c4d');
  await page.locator('#output-path').fill(output); await page.locator('#output-path').blur();
  await page.locator('#export-model-only').click();
  await until(() => Boolean(releaseModel), 'model-only native response');
  assert.equal(await page.locator('#export-model-only').isDisabled(), true);
  assert.equal(await page.locator('#output-path').isDisabled(), true);
  assert.equal(await page.locator('#create-stager-rig').isDisabled(), true);
  assert.equal((await page.evaluate(() => window.whitehoundPrepareClose())).busy, true);
  assert.deepEqual(modelRequests[0], [entity, 'Gameplay1P_model', output,
    {rootPath:assets, includeMesh:true, bakeTextures:true, objectNames:{}}]);
  releaseModel(); releaseModel = null;
  await page.waitForFunction(() => document.querySelector('#export-queue-status').textContent.startsWith('Model saved without animation:'));
  assert.equal(await page.locator('#export-queue-status').innerText(), `Model saved without animation: ${path.join(output,'Gameplay1P_model.c4d')}`);
  assert.equal(await page.locator('#export-model-warnings').isVisible(), true);
  assert.equal(await page.locator('#export-model-warnings').evaluate(details => details.open), false, 'Warnings start collapsed.');
  await page.locator('#export-model-warnings > summary').click();
  assert.deepEqual(await page.locator('#export-model-warning-list li').allTextContents(), modelWarnings);
  assert.equal(await page.locator('#export-model-warning-list').isVisible(), true, 'Full warning text is available in the disclosure.');
  await page.locator('#export-model-warnings > summary').click();
  assert.deepEqual(await getQueue(), []);
  assert.equal(saveRequests.length, 0, 'Rest-pose export never adds a temporary animation queue entry.');
  await page.screenshot({path:path.join(scratch,'export-model.png')});
  await closeDialog();
  await choose(armsA, 'model-0');
  const previewBeforeModel = await page.evaluate(() => ({assignments:window.qaViewport.assignments.map(row => [row.modelId,row.clip.path]),frame:document.querySelector('#frame-input').value}));
  await openDialog();
  await page.locator('#export-model-only').click();
  await until(() => modelRequests.length === 2 && Boolean(releaseModel), 'model export with a preview clip assigned');
  assert.equal(await page.locator('#export-model-warnings').isVisible(), false, 'A new model export clears previous warnings.');
  assert.equal(await page.locator('#export-model-warning-list li').count(), 0);
  releaseModel(); releaseModel = null;
  await page.waitForFunction(() => !document.querySelector('#export-model-only').disabled);
  assert.equal(await page.locator('#export-model-warnings').isVisible(), false);
  assert.deepEqual(modelRequests[1], modelRequests[0], 'Preview clip assignments never enter a rest-pose export.');
  assert.deepEqual(await page.evaluate(() => ({assignments:window.qaViewport.assignments.map(row => [row.modelId,row.clip.path]),frame:document.querySelector('#frame-input').value})), previewBeforeModel);
  await closeDialog();
  await openAnimationSetup(page);
  await page.locator('#export-animation-set').click();
  assert.match(await page.locator('#animation-set-export-status').innerText(), /Enter a nickname/);
  assert.equal(saveRequests.length, 0, 'An empty nickname cannot create an export.');
  await openAnimationSetup(page);
  await page.locator('#animation-set-name').fill('Reload'); await page.locator('#animation-set-name').blur();
  await pause(800);
  assert.equal(saveRequests.length, 0, 'Name changes and blur do not add or export a setup.');
  assert.deepEqual(await getQueue(), []);
  assert.deepEqual(runRequests, []);
  const single = await add('Reload', 1);
  assert.equal(single.name, 'Gameplay1P_Reload');
  assert.equal(single.motionClipName, 'Reload');
  assert.equal(single.entityPath, entity);
  assert.equal(single.rootPath, assets);
  assert.deepEqual(single.assignments, [{modelId:'model-0',clipPath:armsA}],
    'A single assigned clip still captures the complete entity path, not a selected-object export.');
  assert.equal('selectedModelId' in single, false);
  assert.deepEqual(single.objectNames, {});
  const literalPrefix = await add('Gameplay1P_Reload', 2);
  assert.equal(literalPrefix.name, single.name, 'A literal prefix may produce the same output filename.');
  assert.equal(literalPrefix.motionClipName, 'Gameplay1P_Reload');
  assert.notEqual(literalPrefix.id, single.id, 'Distinct motion nicknames are not deduplicated solely by filename.');
  await openDialog();
  assert.equal(await page.locator('#export-menu [role="tab"], #export-selected, #fbx-mesh, #fbx-root-motion').count(), 0);
  assert.equal(await page.locator('#output-path').isVisible(), true);
  assert.equal(await page.locator('#export-model-only').isVisible(), true);
  assert.equal(await page.locator('#open-export-output').isVisible(), true);
  assert.equal(await page.locator('#create-stager-rig').isVisible(), true);
  assert.equal(await queueRow(single.id).locator('.export-queue-name').innerText(), 'Reload');
  await queueRow(literalPrefix.id).locator('.export-queue-remove').click();
  await page.waitForFunction(() => document.querySelectorAll('.export-queue-row').length === 1);
  assert.deepEqual(await getQueue(), [single], 'Removing a differently named motion snapshot keeps the original intact.');
  assert.equal(await selection(single.id).isChecked(), false);
  assert.match(await queueRow(single.id).innerText(), /Gameplay1P\.owentity · 1 assigned animation/);
  assert.equal(await page.locator('#create-stager-rig').isDisabled(), true);
  await closeDialog();
  await choose(gun, 'model-1');
  assert.equal(await page.locator('#timeline').getAttribute('max'), '90', 'The combined preview retains the longest clip.');
  // Delay the real persistence request to exercise Add's pending-rename barrier.
  // The response still comes from the real backend and its isolated catalog.
  await page.route('**/api/save_object_name', async route => {
    await new Promise(resolve=>{releaseRename=resolve;});
    await route.continue();
  }, {times:1});
  if (!(await page.locator('#objects-list').isVisible())) await page.locator('#objects-menu > summary').click();
  const armsNode=page.locator('#objects-list [data-node-key="model:model-0"]');
  await armsNode.focus();await page.keyboard.press('F2');
  await page.locator('#objects-list .object-rename-input').fill('Arms 日本語');
  await page.locator('#objects-list .object-rename-input').press('Enter');
  await until(()=>Boolean(releaseRename),'held object-name save');
  const addingPair=add('ADS_Up_日本語',2);
  await page.waitForFunction(()=>document.querySelector('#export-animation-set').textContent==='Adding…');
  assert.equal(saveRequests.length,2,'A queue snapshot waits until the pending object name is persisted.');
  releaseRename();releaseRename=null;
  const pair = await addingPair;
  assert.equal(pair.name, 'Gameplay1P_ADS_Up_日本語');
  assert.equal(pair.motionClipName, 'ADS_Up_日本語', 'Nickname underscores and Unicode remain literal.');
  assert.deepEqual(pair.assignments, [{modelId:'model-0',clipPath:armsA},{modelId:'model-1',clipPath:gun}]);
  assert.deepEqual(pair.objectNames, {'model:model-0':'Arms 日本語'});
  await armsNode.focus();await page.keyboard.press('F2');
  await page.locator('#objects-list .object-rename-input').fill('Later arms');
  await page.locator('#objects-list .object-rename-input').press('Enter');
  await page.waitForFunction(()=>!document.querySelector('#objects-list .object-rename-input'));
  await choose(armsB, 'model-0');
  const changed = await add('Gameplay1P_changed', 3);
  assert.equal(changed.name, 'Gameplay1P_changed', 'An explicit entity prefix is not duplicated.');
  assert.equal(changed.motionClipName, 'Gameplay1P_changed', 'A deliberately typed prefix is part of the nickname.');
  assert.deepEqual(changed.assignments, [{modelId:'model-1',clipPath:gun},{modelId:'model-0',clipPath:armsB}]);
  assert.deepEqual(changed.objectNames, {'model:model-0':'Later arms'});
  assert.deepEqual((await getQueue())[1],pair,'Later object renaming cannot alter saved export labels.');
  assert.deepEqual((await getQueue())[0], single, 'Later browsing and assignments cannot mutate earlier snapshots.');
  await openDialog();
  assert.deepEqual(await page.locator('.export-queue-check').evaluateAll(checks => checks.map(check => check.checked)), [false,false,false]);
  await selection(single.id).focus();
  await page.keyboard.press('Space');
  assert.equal(await selection(single.id).isChecked(), true);
  assert.equal(await selection(single.id).evaluate(check => document.activeElement === check), true,
    'Selecting an export with Space keeps keyboard focus on the same checkbox.');
  assert.equal(await page.locator('#export-queue-summary').innerText(), '1 of 3 selected');
  const inserts = [];
  let legacyFailure = true, holdRig = false, rejectRig = false;
  await page.route('**/api/stager_rig_destination', route => route.fulfill({json:{ok:true,data:{
    instance:'test-instance',documentId:'doc-id',documentName:'Watchpoint test.c4d',motionTargetName:'Joints',
    cameras:[{name:'POV Camera',id:'camera-id'}],rootMotionObjects:[{name:'Locomotion',id:'node-3'}],
    existingRigs:{actor:{needsRepair:true}},
  }}}));
  await page.route('**/api/create_stager_rig', async route => {
    if (legacyFailure) {
      legacyFailure = false;
      return route.fulfill({json:{ok:false,error:'The registered rig or its Motion System target is missing. Restore it before importing.'}});
    }
    inserts.push(route.request().postDataJSON()[0]);
    if (holdRig) await new Promise(resolve => {releaseRig = resolve;});
    if (rejectRig) return route.fulfill({json:{ok:false,error:'Cinema 4D destination is no longer available.'}});
    return route.fulfill({json:{ok:true,data:{repairedRegistration:true,warnings:['Test import warning']}}});
  });
  await page.locator('#create-stager-rig').click();
  await page.waitForFunction(() => !document.querySelector('#stager-insert').disabled);
  assert.equal(await page.locator('#stager-document').innerText(), 'Watchpoint test.c4d');
  assert.equal(await page.locator('#stager-camera').inputValue(), 'camera-id');
  assert.equal(await page.locator('[aria-label^="Role for"], [aria-label^="Input for"], #stager-sources').count(), 0);
  assert.match(await page.locator('#stager-source-summary').innerText(), /1 selected animation.*one rig.*Assign Idle and controls in Stager/);
  await page.locator('#stager-kind').selectOption('actor');
  assert.equal(await page.locator('#stager-target').innerText(), 'Joints');
  assert.equal(await page.locator('#stager-insert').innerText(), 'Repair rig');
  assert.equal(await page.locator('#stager-root-motion, #stager-root-label').count(), 0);
  await page.locator('#stager-insert').click();
  await page.waitForFunction(() => document.querySelector('#stager-status').classList.contains('error'));
  assert.match(await page.locator('#stager-status').innerText(), /restore it before importing.*Avolition C4D plugin 0\.26\.0/i);
  await page.locator('#stager-insert').click();
  await page.waitForFunction(() => !document.querySelector('#stager-rig-dialog').open);
  assert.deepEqual(inserts, [{instance:'test-instance',documentId:'doc-id',kind:'actor',cameraId:'',
    rootMotionId:'',actions:[{id:single.id}]}]);
  assert.match(await page.locator('#export-queue-status').innerText(), /registration repaired in Watchpoint test\.c4d.*Refresh scene/);
  assert.equal(await page.locator('#stager-warnings').isVisible(), true);
  assert.equal(await selection(single.id).isChecked(), true, 'Rig import preserves the selection for a deliberate update.');
  assert.equal(await queueRow(single.id).locator('.export-queue-name').innerText(), 'Reload');
  assert.equal(await page.locator('#create-stager-rig').isEnabled(), true);
  await page.locator('#output-path').fill(output); await page.locator('#output-path').blur();
  await page.waitForFunction(async expected => {const result = await window.pywebview.api.bootstrap();
    return result.ok && result.data.outputFolder === expected;}, output);
  await closeDialog();
  await page.locator('#tab-toolchain').click();
  assert.equal(await page.locator('#toolchain-directories').isVisible(), true);
  await page.locator('#tab-animations').click();
  await openDialog();
  assert.equal(await selection(single.id).isChecked(), true, 'Tab and dialog switches preserve this session selection.');
  await closeDialog();

  // Restart the actual server/profile, not just a mocked bootstrap response.
  await page.goto('about:blank'); await stopBackend(); address = await startBackend();
  await page.goto(address); await ready();
  assert.deepEqual(await getQueue(), [single,pair,changed], 'Every snapshot survives a real application backend restart.');
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(profile,'catalog.json'),'utf8')).exportQueue.map(entry => entry.motionClipName),
    ['Reload','ADS_Up_日本語','Gameplay1P_changed'], 'Exact nicknames survive persisted catalog storage and backend restart.');
  await openDialog();
  assert.deepEqual(await page.locator('.export-queue-check').evaluateAll(checks => checks.map(check => check.checked)), [false,false,false],
    'Restoring a queue does not silently opt saved entries into writing files.');
  assert.equal(await page.locator('#output-path').inputValue(), output);
  assert.equal(await page.locator('#create-stager-rig').isDisabled(), true);
  await selection(single.id).check(); await selection(changed.id).check();
  holdRig = true;
  await page.locator('#create-stager-rig').click();
  await page.waitForFunction(() => !document.querySelector('#stager-insert').disabled);
  assert.match(await page.locator('#stager-source-summary').innerText(), /2 selected animations.*one rig/);
  await page.screenshot({path:path.join(scratch,'rig-review.png')});
  // POV keeps camera selection, but no role, Idle, or input binding is required.
  await page.locator('#stager-insert').click();
  await until(() => Boolean(releaseRig), 'combined rig import response');
  assert.deepEqual(inserts.at(-1), {instance:'test-instance',documentId:'doc-id',kind:'pov',cameraId:'camera-id',
    rootMotionId:'',actions:[{id:single.id},{id:changed.id}]});
  const closing = await page.evaluate(() => window.whitehoundPrepareClose());
  assert.equal(closing.ok, false);
  assert.equal(closing.busy, true, 'Closing during a native import returns promptly and leaves the app usable.');
  assert.equal(await page.locator('#stager-insert').isDisabled(), true);
  assert.equal(await page.locator('#stager-cancel').isDisabled(), true);
  assert.equal(await selection(pair.id).isDisabled(), true);
  assert.equal(await page.locator('#output-path').isDisabled(), true);
  assert.equal(inserts.length, 2, 'Both selected setups are sent in one rig import, never individual file exports.');
  releaseRig(); releaseRig = null; holdRig = false;
  await page.waitForFunction(() => !document.querySelector('#stager-rig-dialog').open);
  assert.equal(await selection(single.id).isChecked(), true);
  assert.equal(await selection(changed.id).isChecked(), true);
  assert.equal(filesBelow(output).length, 0, 'Native responses were explicitly simulated; no output file is claimed.');
  assert.deepEqual(runRequests, [], 'The unified manager never exports a mesh separately for each animation.');
  await selection(single.id).uncheck(); await selection(changed.id).uncheck(); await selection(pair.id).check();
  rejectRig = true;
  await page.locator('#create-stager-rig').click();
  await page.waitForFunction(() => !document.querySelector('#stager-insert').disabled);
  await page.locator('#stager-insert').click();
  await page.waitForFunction(() => document.querySelector('#stager-status').classList.contains('error'));
  assert.match(await page.locator('#stager-status').innerText(), /destination is no longer available/);
  assert.equal(await page.locator('#stager-insert').isEnabled(), true, 'A failed import can be explicitly retried.');
  await page.locator('#stager-cancel').click();
  await page.waitForFunction(() => !document.querySelector('#create-stager-rig').disabled);
  assert.equal(await selection(pair.id).isChecked(), true, 'Failed work remains selected for an explicit retry.');
  assert.equal(filesBelow(bridge).filter(file => /request\.json$/.test(file)).length, 0, 'No job was sent to a native Cinema instance.');
  await page.screenshot({path:path.join(scratch,'unified-export-manager.png')});
  await queueRow(pair.id).locator('.export-queue-remove').click();
  await page.waitForFunction(() => document.querySelectorAll('.export-queue-row').length === 2);
  assert.deepEqual(await getQueue(), [single,changed], 'Removing an entry changes the real saved queue.');
  assert.deepEqual(legacyExportRequests, [], 'The renderer never invokes legacy auto-export APIs.');
  assert.deepEqual(sourceHashes(), originals, 'Naming, queueing, previewing and failed export leave source bytes unchanged.');
  assert.deepEqual(errors, []);
  Object.assign(report, {passed:true,saveRequests:saveRequests.length,runRequests:runRequests.length,modelRequests:modelRequests.length,
    modelOnlyWithoutQueue:true,modelOnlyIncludesMesh:true,modelOnlyPreservesPreview:true,collapsedModelWarnings:true,
    wholeEntitySnapshots:true,singleAndMultipleAssignments:true,noNameBlurExport:true,
    immutableSnapshots:true,objectNamesCaptured:true,awaitsPendingRename:true,realRestartPersistence:true,initialAndRestoredUnchecked:true,
    oneRigRequestForMultipleSources:true,noRoleOrIdleRequirement:true,failedImportRetainsSelection:true,unifiedManager:true,
    removalPersisted:true,sourceFilesUnchanged:true,oldControlsRemoved:true,searchSortSharedGroup:true,
    nicknameStartsAndResetsBlank:true,exactMotionClipNames:['Reload','ADS_Up_日本語','Gameplay1P_changed'],
    motionClipNameIndependentOfFilename:true,distinctNicknamesSharingFilenamePreserved:true});
  console.log(JSON.stringify(report));
})().catch(error => {
  report.error = String(error.stack || error); report.serverLog = serverLog;
  console.error(error); process.exitCode = 1;
}).finally(async () => {
  releaseRig?.();
  releaseRename?.();
  releaseModel?.();
  fs.writeFileSync(path.join(scratch,'report.json'), JSON.stringify(report,null,2));
  await browser?.close(); await stopBackend();
});
