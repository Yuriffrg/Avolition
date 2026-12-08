export function setupNickname(entry) {
  if (entry.motionClipName) return entry.motionClipName;
  const prefix = entry.entityPath.split(/[\\/]/).pop().replace(/\.[^.]*$/, '') + '_';
  return entry.name.startsWith(prefix) ? entry.name.slice(prefix.length) : entry.name;
}
export function editStagerRig(api, entries) {
  const $ = id => document.getElementById(id);
  const dialog = $('stager-rig-dialog'), kind = $('stager-kind'), camera = $('stager-camera');
  const status = $('stager-status'), submit = $('stager-insert');
  let review, inserting = false, result = '';
  function showTarget() {
    const existing = review?.existingRigs?.[kind.value];
    $('stager-target').textContent = existing?.targetName || review?.motionTargetName || '';
    const notice = $('stager-existing');
    notice.hidden = !existing;
    if (existing) notice.textContent = existing.needsRepair
      ? 'This registration has missing scene links. Import will repair them using the selected setups and keep your Stager bindings.'
      : 'This rig is registered. New animations join the existing rig; your Stager assignments are kept.';
    submit.textContent = existing?.needsRepair ? 'Repair rig' : existing ? 'Update rig' : 'Create rig';
    camera.disabled = Boolean(existing?.cameraId);
    if (existing?.cameraId) camera.value = existing.cameraId;
  }
  function render() {
    showTarget();
    $('stager-camera-label').hidden = kind.value !== 'pov';
    $('stager-source-summary').textContent = `${entries.length} selected animation${entries.length === 1 ? '' : 's'} will become Motion Sources on one rig. Assign Idle and controls in Stager.`;
    $('stager-source-summary').title = entries.map(setupNickname).join('\n');
  }
  function fail(text) {
    const legacyMissingRig = 'The registered rig or its Motion System target is missing. Restore it before importing.';
    status.textContent = text === legacyMissingRig
      ? text + ' To repair the links on import, install Avolition C4D Bridge 0.7.16 and Avolition Stager 0.25.1, then restart Cinema 4D.'
      : text;
    status.classList.add('error');
  }
  kind.value = /Gameplay3P\.owentity$/i.test(entries[0].entityPath) ? 'actor' : 'pov';
  camera.replaceChildren(new Option('Choose camera…',''));
  review = null; submit.disabled = true;
  $('stager-document').textContent = 'Checking Cinema 4D…'; $('stager-target').textContent = '';
  status.textContent = ''; status.classList.remove('error'); kind.onchange = render;
  $('stager-cancel').disabled = false;
  $('stager-cancel').onclick = () => dialog.close();
  dialog.oncancel = event => { if (inserting) event.preventDefault(); };
  render(); dialog.showModal();
  const done = new Promise(resolve => dialog.addEventListener('close', () => resolve(result), {once:true}));
  const request = api('stager_rig_destination', entries.map(entry=>entry.id));
  submit.onclick = async () => {
    if (!review || inserting) return;
    const actions = entries.map(entry => ({id:entry.id}));
    if (kind.value==='pov' && !camera.value) return fail('Choose the POV camera in the destination project.');
    inserting = true; submit.disabled = true; $('stager-cancel').disabled = true;
    const inputs = Array.from(dialog.querySelectorAll('select')); inputs.forEach(input => input.disabled = true);
    status.classList.remove('error'); status.textContent = 'Preparing the rig in Cinema 4D…';
    try {
      const report = await api('create_stager_rig',{instance:review.instance,documentId:review.documentId,kind:kind.value,
        cameraId:kind.value==='pov'?camera.value:'',rootMotionId:'',actions});
      const outcome = report.repairedRegistration ? 'Rig registration repaired in ' : 'Rig ready in ';
      result = {message:outcome+review.documentName+'. Click Refresh scene in Stager.', warnings:report.warnings || []};
      dialog.close();
    } catch (error) { fail(error.message || String(error)); }
    finally { inserting = false; submit.disabled = false; $('stager-cancel').disabled = false; inputs.forEach(input=>input.disabled=false); showTarget(); }
  };
  // Keep the queue locked until a cancelled lookup finishes, so an earlier lookup
  // cannot populate the next dialog with another project's camera identities.
  return (async () => {
    try {
      review = await request;
      if (dialog.open) {
        $('stager-document').textContent = review.documentName;
        for (const item of review.cameras) camera.add(new Option(item.label || item.name,item.id));
        if (review.cameras.length===1) camera.value = review.cameras[0].id;
        showTarget();
        submit.disabled = false;
      }
    } catch (error) { $('stager-document').textContent = 'Unavailable'; fail(error.message || String(error)); }
    return done;
  })();
}
