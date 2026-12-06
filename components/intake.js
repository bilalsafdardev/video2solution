// React intake form for both supported workflows.
import {S, hashFile, notify, post, say} from './shared.js'

const {useState, useRef} = window.React
const html = window.htm.bind(window.React.createElement)
const MAX_FILES = 20
const MAX_UPLOAD_BYTES = 50 * 1024 * 1024

export function Intake({actions}) {
  const [workflow, setWorkflow] = useState(S.intakeWorkflow || 'A')
  const [url, setUrl] = useState('')
  const [instruction, setInstruction] = useState('')
  const [engine, setEngine] = useState('auto')
  const [outputType, setOutputType] = useState('prompt')
  const [template, setTemplate] = useState('')
  const [isPlaylist, setIsPlaylist] = useState(false)
  const [playlistMode, setPlaylistMode] = useState('parallel')
  const [busy, setBusy] = useState(false)
  const [duplicate, setDuplicate] = useState(false)
  const [urlError, setUrlError] = useState(false)
  const [instructionError, setInstructionError] = useState(false)
  const fileInput = useRef(null)

  const addFiles = list => {
    let total = S.selectedFiles.reduce((sum, file) => sum + file.size, 0)
    let rejectedSize = 0
    let rejectedCount = 0
    const files = [...S.selectedFiles]
    for (const file of list) {
      if (files.length >= MAX_FILES) { rejectedCount++; continue }
      if (total + file.size > MAX_UPLOAD_BYTES) { rejectedSize++; continue }
      files.push(file)
      total += file.size
    }
    S.selectedFiles = files
    notify()
    if (rejectedSize || rejectedCount) {
      say(`${files.length} file(s) selected. ${rejectedSize ? 'Some exceed the 50 MB total limit. ' : ''}${rejectedCount ? 'The 20-file limit was reached.' : ''}`, 'err')
    }
  }

  const submit = async force => {
    const cleanUrl = url.trim()
    const cleanInstruction = instruction.trim()
    setUrlError(workflow === 'A' && !cleanUrl)
    setInstructionError(!cleanInstruction)
    setDuplicate(false)
    if ((workflow === 'A' && !cleanUrl) || !cleanInstruction) {
      const message = workflow === 'A'
        ? (cleanInstruction ? 'Add a valid source URL before starting.' : 'Add a source URL and instruction before starting.')
        : 'Add an instruction before starting.'
      say(message, 'err')
      const target = document.getElementById(workflow === 'A' && !cleanUrl ? 'url' : 'instr')
      target?.focus()
      return
    }
    const data = {
      workflow, url: cleanUrl, instructions: cleanInstruction, engine,
      output_type: outputType, is_playlist: isPlaylist, playlist_mode: playlistMode,
      template,
    }
    setBusy(true)
    try {
      const hashes = await Promise.all(S.selectedFiles.map(hashFile))
      const result = await post('/api/duplicate', {url: data.url, hashes})
      if (!force && (result.duplicate_url || result.documents?.length || result.bundle)) {
        setDuplicate(true)
        const count = (result.duplicate_url ? 1 : 0)
          + (result.documents?.length || 0)
          + (result.bundle ? (result.bundle.files?.length || 1) : 0)
        say(`Possible duplicate: ${count} file(s) already in a run.`, 'err')
        return
      }
      await actions.run({...data, force}, [...S.selectedFiles])
    } catch (error) {
      say('Error: ' + error.message, 'err')
    } finally {
      setBusy(false)
    }
  }

  return html`
    <div className="panel-head"><h2>New run</h2></div>
    <div className="form-scroll">
      <fieldset className="form-group">
        <legend>What is your source?</legend>
        <div className="source-choice" role="radiogroup" aria-label="Source type">
          <label className=${workflow === 'A' ? 'choice on' : 'choice'}>
            <input type="radio" name="workflow" value="A" checked=${workflow === 'A'}
                   onChange=${() => setWorkflow('A')} />
            <span><strong>Video link</strong><small>YouTube video or playlist</small></span>
          </label>
          <label className=${workflow === 'B' ? 'choice on' : 'choice'}>
            <input type="radio" name="workflow" value="B" checked=${workflow === 'B'}
                   onChange=${() => setWorkflow('B')} />
            <span><strong>My files</strong><small>Documents, slides, notes</small></span>
          </label>
        </div>
      </fieldset>

      <fieldset className="form-group">
        <legend>Your material</legend>
        ${workflow === 'A' && html`
          <div className="field">
            <label htmlFor="url">YouTube link</label>
            <input id="url" type="url" inputMode="url" autoComplete="url"
                   placeholder="https://www.youtube.com/watch?v=…"
                   aria-invalid=${urlError} value=${url}
                   onChange=${e => { setUrl(e.target.value); setUrlError(false) }} />
            <span className="helper">Paste one video link or a playlist link.</span>
            ${urlError && html`<span className="helper field-error">Paste a YouTube link to continue.</span>`}
          </div>`}
        <div className="field">
          <label htmlFor="instr">What should we make?</label>
          <textarea id="instr" autoComplete="off"
                    placeholder="e.g. turn this into a 5-step build plan…"
                    aria-invalid=${instructionError} value=${instruction}
                    onChange=${e => { setInstruction(e.target.value); setInstructionError(false) }} />
          <span className="helper">Write the result you want, in your own words.</span>
          ${instructionError && html`<span className="helper field-error">Write what you want first.</span>`}
        </div>
        ${workflow === 'A' && html`
          <div className="field">
            <label htmlFor="engine">How to read the video</label>
            <select id="engine" value=${engine} onChange=${e => setEngine(e.target.value)}>
              <option value="auto">Auto — captions, then Groq, then offline</option>
              <option value="captions">Captions only — free</option>
              <option value="groq">Groq</option>
              <option value="groq-translate">Groq — translate to English</option>
              <option value="local">Offline</option>
            </select>
            <span className="helper">Auto is fine for most runs. Captions are free.</span>
          </div>`}
        <div className="field">
          <label htmlFor="outputType">Result format</label>
          <select id="outputType" value=${outputType} onChange=${e => setOutputType(e.target.value)}>
            <option value="guide">Guide — steps, prerequisites, and checks</option>
            <option value="directive">Directive — MUST / SHOULD rules</option>
            <option value="note">Note — short summary with source lines</option>
            <option value="prompt">Prompt — System and User pair</option>
          </select>
          <span className="helper">Prompt is the default.</span>
        </div>
        <div className="field">
          <label htmlFor="template">Template (optional)</label>
          <select id="template" value=${template} onChange=${e => setTemplate(e.target.value)}>
            <option value="">None — use the default result</option>
            <option value="hermes-vault">Hermes Vault setup guide</option>
          </select>
          <span className="helper">Adds a fixed Required Result contract for that template.</span>
        </div>
      </fieldset>

      <fieldset className="form-group">
        <legend>More files</legend>
        <div className="field">
          <div className="drop" role="button" tabIndex="0" aria-label="Choose or drop files"
               onClick=${() => fileInput.current?.click()}
               onKeyDown=${e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileInput.current?.click() } }}
               onDragOver=${e => { e.preventDefault(); e.currentTarget.classList.add('hot') }}
               onDragLeave=${e => e.currentTarget.classList.remove('hot')}
               onDrop=${e => { e.preventDefault(); e.currentTarget.classList.remove('hot'); addFiles([...e.dataTransfer.files]) }}>
            <strong>Drop files here</strong> or click to browse
          </div>
          <input ref=${fileInput} type="file" multiple hidden aria-label="Choose files"
                 onChange=${e => { addFiles([...e.target.files]); e.target.value = '' }} />
          <div className="chips">
            ${S.selectedFiles.map((file, index) => html`
              <div key=${file.name + file.size + index} className="chip">
                <span title=${file.name}>${file.name}</span><small>${(file.size / 1024).toFixed(0)}K</small>
                <button type="button" aria-label=${'Remove ' + file.name}
                        onClick=${() => { S.selectedFiles = S.selectedFiles.filter((_, i) => i !== index); notify() }}>×</button>
              </div>`)}
          </div>
          <span className="helper">PDF, Word, Excel, slides, images, and notes. Up to 20 files, 50 MB total.</span>
        </div>
      </fieldset>

      ${workflow === 'A' && html`
        <fieldset className="form-group">
          <legend>Playlist</legend>
          <div className="check-row">
            <input type="checkbox" id="isPlaylist" checked=${isPlaylist}
                   onChange=${e => setIsPlaylist(e.target.checked)} />
            <label htmlFor="isPlaylist">This link is a playlist</label>
          </div>
          <span className="helper">Turn this on for a playlist link. We will process each video.</span>
          ${isPlaylist && html`
            <div className="check-sub">
              <label htmlFor="playlistMode">Order</label>
              <select id="playlistMode" value=${playlistMode}
                      onChange=${e => setPlaylistMode(e.target.value)}>
                <option value="parallel">All at once — up to 3 videos</option>
                <option value="sequential">One by one — in order</option>
              </select>
            </div>`}
        </fieldset>`}
    </div>
    <div className="action-bar">
      <button className="primary" type="button" disabled=${busy}
              aria-busy=${busy} onClick=${() => submit(false)}>
        ${busy ? 'Checking…' : 'Start run'}
      </button>
      ${duplicate && html`
        <button className="btn small" type="button" disabled=${busy}
                onClick=${() => submit(true)}>Redo anyway</button>`}
      <div id="msg" className=${S.noticeKind} role="status" aria-live="polite">${S.notice}</div>
      <span className="helper">Use <b>Stop</b> in the header to cancel at any stage.</span>
    </div>`
}
