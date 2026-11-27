// Intake component: grouped form, progressive disclosure, local duplicate check.
import { $, esc, S, hashFile, say, post } from './shared.js'

const MAX_FILES = 20
const MAX_UPLOAD_BYTES = 50 * 1024 * 1024

export function mountIntake(root, actions) {
  // Static template only; no user data interpolated here.
  root.innerHTML = `
    <div class="panel-head">
      <h2>New run</h2>
      <span class="eyebrow">A / B</span>
    </div>

    <div class="form-scroll">
      <fieldset class="form-group">
        <legend>Workflow</legend>
        <div class="field">
          <label for="workflow">Choose a path</label>
          <select id="workflow" name="workflow">
            <option value="A">A — video URL → transcript → prompt</option>
            <option value="B">B — instruction + documents only</option>
          </select>
          <span class="helper">A transcribes first. B skips video entirely.</span>
        </div>
      </fieldset>

      <fieldset class="form-group">
        <legend>Source</legend>
        <div class="field" id="urlField">
          <label for="url">YouTube URL</label>
          <input id="url" name="url" type="url" inputmode="url" autocomplete="url" placeholder="https://www.youtube.com/watch?v=…" aria-describedby="urlHelp urlError">
          <span class="helper" id="urlHelp">Video or playlist link. Required for Workflow A.</span>
          <span class="helper field-error hidden" id="urlError">Paste a URL for Workflow A.</span>
        </div>
        <div class="field">
          <label for="instr">Instruction <span class="eyebrow">required</span></label>
          <textarea id="instr" name="instructions" autocomplete="off" placeholder="e.g. turn this into a 5-step build plan…" aria-describedby="instrHelp instrError"></textarea>
          <span class="helper" id="instrHelp">Tell Hermes what to do with the transcript and files.</span>
          <span class="helper field-error hidden" id="instrError">Write an instruction first.</span>
        </div>
        <div class="field">
          <label for="engine">Transcript engine</label>
          <select id="engine" name="engine">
            <option value="auto">auto — captions → Groq → offline</option>
            <option value="captions">captions only (free)</option>
            <option value="groq">Groq</option>
            <option value="groq-translate">Groq → English</option>
            <option value="local">offline</option>
          </select>
          <span class="helper">Used only in Workflow A.</span>
        </div>
      </fieldset>

      <fieldset class="form-group">
        <legend>Additional files</legend>
        <div class="field">
          <div class="drop" id="drop" tabindex="0" role="button" aria-label="Choose or drop files">
            <strong>Drop files here</strong>
            or click to browse · max 20 files / 50 MB total
          </div>
          <input id="files" name="files" type="file" multiple hidden>
          <div class="chips" id="chips"></div>
          <span class="helper">PDFs, Word, Excel, slides, images, notes.</span>
        </div>
      </fieldset>

      <fieldset class="form-group">
        <legend>Options</legend>
        <div class="checks">
          <div class="check-row">
            <input type="checkbox" id="isPlaylist" name="is_playlist">
            <label for="isPlaylist">Input is a playlist</label>
          </div>
          <div class="check-sub hidden" id="playlistSub">
            <label for="playlistMode">Playlist mode</label>
            <select id="playlistMode" name="playlist_mode">
              <option value="parallel">parallel — up to 3 at once</option>
              <option value="sequential">1-by-1 — in order</option>
            </select>
          </div>
          <div class="check-row">
            <input type="checkbox" id="hermesFlavor" name="hermes_ready">
            <label for="hermesFlavor">Hermes-ready output <span class="eyebrow">opt-in</span></label>
          </div>
          <span class="helper">Adds the Hermes vault / wiki setup contract when your instruction asks for one. Otherwise it only sets the target label in the document.</span>
          <div class="check-row">
            <input type="checkbox" id="deep" name="deep_extraction">
            <label for="deep">Deep extraction (chunked) <span class="eyebrow">long videos</span></label>
          </div>
        </div>
      </fieldset>
    </div>

    <div class="action-bar">
      <button class="primary" id="go" type="button">Run workflow</button>
      <div id="msg" role="status" aria-live="polite" aria-atomic="true"></div>
      <span class="helper">Use <b>Stop</b> in the header to cancel at any stage.</span>
    </div>`

  const wf = $('workflow'), urlField = $('urlField'), files = $('files'), drop = $('drop')
  const isPlaylist = $('isPlaylist'), playlistSub = $('playlistSub')

  const renderChips = () => {
    // Static markup; file names are escaped with esc() before insertion.
    $('chips').innerHTML = S.selectedFiles.map((f,i) =>
      `<div class="chip"><span title="${esc(f.name)}">${esc(f.name)}</span><small>${(f.size/1024).toFixed(0)}K</small><button data-i="${i}" aria-label="Remove file">×</button></div>`).join('')
    $('chips').querySelectorAll('button').forEach(b => b.onclick = () => {
      S.selectedFiles.splice(+b.dataset.i,1); renderChips()
    })
  }
  const addFiles = list => {
    let total = S.selectedFiles.reduce((sum, file) => sum + file.size, 0)
    let added = 0
    let rejectedSize = 0
    let rejectedCount = 0
    for (const file of list) {
      if (S.selectedFiles.length >= MAX_FILES) { rejectedCount++; continue }
      if (total + file.size > MAX_UPLOAD_BYTES) { rejectedSize++; continue }
      S.selectedFiles.push(file)
      total += file.size
      added++
    }
    renderChips()
    if (rejectedSize || rejectedCount) {
      say(`${added} file(s) added. ${rejectedSize ? 'Some exceed the 50 MB total limit. ' : ''}${rejectedCount ? 'The 20-file limit was reached.' : ''}`, 'err')
    }
  }
  wf.onchange = () => urlField.classList.toggle('hidden', wf.value === 'B')
  const setError = (inputId, errorId, bad) => {
    $(errorId).classList.toggle('hidden', !bad)
    $(inputId).setAttribute('aria-invalid', bad ? 'true' : 'false')
    return !bad
  }
  const validateUrl = () => wf.value === 'B' || setError('url','urlError', !$('url').value.trim())
  const validateInstr = () => setError('instr','instrError', !$('instr').value.trim())
  $('url').addEventListener('blur', validateUrl)
  $('url').addEventListener('input', () => setError('url','urlError', false))
  $('instr').addEventListener('blur', validateInstr)
  $('instr').addEventListener('input', () => setError('instr','instrError', false))
  isPlaylist.onchange = () => playlistSub.classList.toggle('hidden', !isPlaylist.checked)
  files.onchange = e => { addFiles([...e.target.files]); e.target.value = '' }
  drop.onclick = () => files.click()
  drop.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); files.click() } }
  drop.ondragover = e => { e.preventDefault(); drop.classList.add('hot') }
  drop.ondragleave = () => drop.classList.remove('hot')
  drop.ondrop = e => { e.preventDefault(); drop.classList.remove('hot'); addFiles([...e.dataTransfer.files]) }

  const collect = () => ({
    workflow: wf.value,
    url: $('url').value.trim(),
    instructions: $('instr').value.trim(),
    engine: $('engine').value,
    is_playlist: isPlaylist.checked,
    playlist_mode: $('playlistMode').value,
    target: $('hermesFlavor').checked ? 'Hermes' : 'AI agent',
    deep: $('deep').checked,
  })

  $('go').onclick = async () => {
    const data = collect()
    if (!validateUrl()) { say('Paste a URL or choose Workflow B.', 'err'); $('url').focus(); return }
    if (!validateInstr()) { say('Write an instruction first.', 'err'); $('instr').focus(); return }
    $('go').disabled = true
    $('go').setAttribute('aria-busy', 'true')
    say('Checking for duplicates…')
    try {
      const hashes = await Promise.all(S.selectedFiles.map(hashFile))
      const dup = await post('/api/duplicate', {url:data.url, hashes})
      if (dup.duplicate_url || dup.documents?.length) {
        say(`Possible duplicate: ${dup.documents?.length || 0} document(s), URL ${dup.duplicate_url ? 'seen' : 'new'}.`, 'err')
        const btn = document.createElement('button')
        btn.className = 'btn small'
        btn.textContent = 'Redo anyway'
        btn.onclick = () => actions.run({...data, force:true})
        $('msg').appendChild(btn)
        return
      }
      await actions.run(data)
    } catch(e) { say('Error: ' + e.message, 'err') }
    finally {
      $('go').disabled = false
      $('go').removeAttribute('aria-busy')
    }
  }

  return {
    collect,
    setBusy: busy => {
      $('go').disabled = busy
      if (busy) $('go').setAttribute('aria-busy', 'true'); else $('go').removeAttribute('aria-busy')
    },
    clearFiles: () => { S.selectedFiles = []; renderChips() },
  }
}
