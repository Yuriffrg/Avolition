// Entries capture source paths and per-object assignments. Selection is deliberately
// session-only: restoring a list never opts an entry into importing a rig.
import {editStagerRig, setupNickname} from './stager-rig.js';

export function createExportQueue(api, hooks) {
  const $ = id => document.getElementById(id);
  let entries = [], selected = new Set();
  let mutation = null, modelExport = null;
  const busy = () => Boolean(mutation || modelExport || hooks.closing());
  const sourceName = value => String(value || '').split(/[\\/]/).pop();
  function message(text, error = false) {
    $('export-queue-status').textContent = text;
    $('export-queue-status').classList.toggle('error', error);
  }
  function render() {
    const list = $('export-queue-list'); list.replaceChildren();
    for (const entry of entries) {
      const row = document.createElement('div'); row.className = 'export-queue-row'; row.role = 'listitem'; row.dataset.exportId = entry.id;
      const check = document.createElement('input'); check.type = 'checkbox'; check.className = 'export-queue-check'; check.dataset.exportId = entry.id;
      const title = setupNickname(entry);
      check.checked = selected.has(entry.id); check.disabled = busy(); check.setAttribute('aria-label', `Select ${title}`);
      check.addEventListener('change', () => { check.checked ? selected.add(entry.id) : selected.delete(entry.id); updateActions(); });
      const info = document.createElement('label'); info.className = 'export-queue-info';
      check.id = 'export-entry-' + entry.id;
      info.htmlFor = check.id;
      const name = document.createElement('span'); name.className = 'export-queue-name'; name.textContent = title;
      const detail = document.createElement('span'); detail.className = 'export-queue-assignment';
      detail.textContent = `${sourceName(entry.entityPath)} · ${entry.assignments.length} assigned animation${entry.assignments.length === 1 ? '' : 's'}`;
      info.title = [entry.entityPath, ...entry.assignments.map(item => `${item.modelId}: ${item.clipPath}`)].join('\n'); info.append(name, detail);
      const remove = document.createElement('button'); remove.type = 'button'; remove.className = 'export-queue-remove'; remove.textContent = 'Remove';
      remove.setAttribute('aria-label', `Remove ${title} from export list`); remove.disabled = busy();
      remove.addEventListener('click', () => removeEntry(entry.id)); row.append(check, info, remove); list.append(row);
    }
    if (!entries.length) {
      const empty = document.createElement('p'); empty.className = 'export-queue-empty';
      empty.textContent = 'Name an animation setup and choose Add to export to queue it here.'; list.append(empty);
    }
    updateActions();
  }
  function updateActions() {
    $('export-queue-summary').textContent = `${selected.size} of ${entries.length} selected`;
    $('create-stager-rig').disabled = !selected.size || busy();
    $('fbx-options-button').title = `Export Manager · ${entries.length} entries`;
    for (const id of ['output-path', 'fbx-textures']) $(id).disabled = busy();
    $('browse-output').disabled = busy() || hooks.browserMode();
    $('open-export-output').disabled = busy();
    updateModel();
    hooks.changed();
  }
  function updateModel() {
    const model = hooks.modelSnapshot();
    $('export-model-only').disabled = busy() || !model;
    $('export-model-only').textContent = modelExport ? 'Exporting model…' : 'Export model without animation';
    $('export-model-name').textContent = model ? `${model.name}.c4d` : 'Load a model to export its rest pose.';
    $('export-model-name').title = model?.entityPath || '';
  }
  function modelWarnings(warnings = []) {
    const rows = Array.isArray(warnings) ? warnings : [];
    $('export-model-warning-list').replaceChildren(...rows.map(warning => {
      const item = document.createElement('li');
      item.textContent = warning;
      return item;
    }));
    const details = $('export-model-warnings');
    details.open = false;
    details.hidden = rows.length === 0;
    details.querySelector('summary').textContent = `Model export warnings (${rows.length})`;
  }
  async function removeEntry(id) {
    if (busy()) return;
    mutation = (async () => {
      try { const result = await api('export_queue_remove', id); entries = result.entries; selected.delete(id); message('Removed from the list. Existing exports are unchanged.'); }
      catch (error) { message(error.message || String(error), true); }
    })(); render();
    try { await mutation; } finally { mutation = null; render(); }
  }
  async function add(snapshot) {
    if (busy()) throw new Error('Wait for the current export-list operation to finish.');
    const same = entries.find(entry => entry.name === snapshot.name && entry.entityPath === snapshot.entityPath && entry.rootPath === snapshot.rootPath
      && entry.motionClipName === snapshot.motionClipName
      && JSON.stringify(entry.assignments) === JSON.stringify(snapshot.assignments)
      && JSON.stringify(entry.objectNames || {}) === JSON.stringify(snapshot.objectNames || {}));
    if (same) return {entry:same, existing:true};
    mutation = api('export_queue_save', snapshot); render();
    try { const result = await mutation; entries = result.entries; selected.delete(result.entry.id); return result; }
    finally { mutation = null; render(); }
  }
  async function runModel() {
    if (busy()) return;
    // The model in the viewport owns this operation, independently of the queue
    // and any selected animation. Capture its identity before awaiting saves.
    const model = hooks.modelSnapshot();
    if (!model) return;
    const output = $('output-path').value.trim();
    const options = {rootPath:model.rootPath, includeMesh:true, bakeTextures:Boolean(hooks.settings().bakeTextures)};
    if (!output) { message('Choose an output directory before exporting.', true); $('output-path').focus(); return; }
    modelExport = (async () => {
      try {
        modelWarnings();
        message(`Exporting ${model.name}.c4d without animation…`);
        options.objectNames = await hooks.prepareModel(model);
        if (!await hooks.saveOutput()) throw new Error($('output-help').textContent || 'Output directory could not be saved.');
        await hooks.saveSettings();
        const result = await api('export_model', model.entityPath, model.name, output, options);
        const file = result.c4dPath || result.path;
        if (result.skipped || !file) throw new Error('Cinema 4D did not return a saved scene.');
        modelWarnings(result.warnings);
        message(`Model saved without animation: ${file}`);
      } catch (error) { message(error.message || String(error), true); }
    })(); render();
    try { await modelExport; } finally { modelExport = null; render(); }
  }
  $('fbx-options-button').addEventListener('click', () => {
    render();
    $('export-menu').showModal();
    ($('create-stager-rig').disabled ? $('close-export-menu') : $('create-stager-rig')).focus();
    $('fbx-options-button').setAttribute('aria-expanded', 'true');
  });
  $('close-export-menu').addEventListener('click', () => $('export-menu').close());
  $('export-menu').addEventListener('close', () => $('fbx-options-button').setAttribute('aria-expanded', 'false'));
  $('create-stager-rig').addEventListener('click', async () => {
    if (busy() || !selected.size) return;
    $('stager-warnings').hidden = true;
    message('');
    mutation = editStagerRig(api, entries.filter(entry => selected.has(entry.id)));
    render();
    try {
      const result = await mutation;
      if (result) {
        message(result.message);
        if (result.warnings.length) {
          const list = $('stager-warning-list');
          list.replaceChildren(...result.warnings.map(warning => {
            const item = document.createElement('li');
            item.textContent = warning;
            return item;
          }));
          $('stager-warnings').open = false;
          $('stager-warnings').hidden = false;
        }
      }
    }
    catch (error) { message(error.message || String(error), true); }
    finally {
      mutation = null;
      render();
      if ($('export-menu').open) $('create-stager-rig').focus();
    }
  });
  $('export-model-only').addEventListener('click', runModel);
  $('open-export-output').addEventListener('click', async () => {
    try { if (!await hooks.saveOutput()) return; const result = await api('open_export_output'); if (typeof result === 'string') message(`Output directory: ${result}`); }
    catch (error) { message(error.message || String(error), true); }
  });
  return {
    restore(value) { entries = Array.isArray(value) ? value : []; selected.clear(); render(); },
    add, busy, render, updateModel, exporting: () => Boolean(modelExport || ($('stager-rig-dialog').open && $('stager-cancel').disabled)),
    async flush() { await mutation; await modelExport; },
  };
}
