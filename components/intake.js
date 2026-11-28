// React intake form for both supported workflows.
import {S, hashFile, notify, post, say} from './shared.js'

const {useState, useRef} = window.React
const html = window.htm.bind(window.React.createElement)
const MAX_FILES = 20
const MAX_UPLOAD_BYTES = 50 * 1024 * 1024

export function Intake({actions}) {
  const [workflow, setWorkflow] = useState('A')
  const [url, setUrl] = useState('')
  const [instruction, setInstruction] = useState('')
  const [engine, setEngine] = useState('auto')
  const [outputType, setOutputType] = useState('prompt')
  const [isPlaylist, setIsPlaylist] = useState(false)
  const [playlistMode, setPlaylistMode] = useState('parallel')
  const [hermes, setHermes] = useState(false)
  const [deep, setDeep] = useState(false)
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
      output_type: outputType, is_playlist: isPlaylist,
      playlist_mode: playlistMode,      target: hermes ? 'Hermes' : 'AI agent', deep,
    }
    setBusy(true)
    try {
      const hashes = await Promise.all(S.selectedFiles.map(hashFile))
      const result = await post('/api/duplicate', {url: data.url, hashes})
      if (!force && (result.duplicate_url || result.documents?.length)) {
        setDuplicate(true)
        say(`Possible duplicate: ${result.documents?.length || 0} document(s), URL ${result.duplicate_url ? 'seen' : 'new'}.`, 'err')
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
    <div className="panel-head"><h2>New run</h2><span className="eyebrow">A / B</span></div>
    <div className="form-scroll">
      <fieldset className="form-group">
        <legend>Workflow</legend>
        <div className="field">
          <label htmlFor="workflow">Choose a path</label>
          <select id="workflow" value=${workflow} onChange=${e => setWorkflow(e.target.value)}>
            <option value="A">A — video URL → transcript → deliverable</option>
            <option value="B">B — instruction + documents only</option>
          </select>
          <span className="helper">A transcribes first. B skips video entirely.</span>
        </div>
      </fieldset>

      <fieldset className="form-group">
        <legend>Source</legend>
        ${workflow === 'A' && html`
          <div className="field">
            <label htmlFor="url">YouTube URL</label>
            <input id="url" type="url" inputMode="url" autoComplete="url"
                   placeholder="https://www.youtube.com/watch?v=…"
                   aria-invalid=${urlError} value=${url}
                   onChange=${e => { setUrl(e.target.value); setUrlError(false) }} />
            <span className="helper">Video or playlist link. Required for Workflow A.</span>
            ${urlError && html`<span className="helper field-error">Paste a URL for Workflow A.</span>`}
          </div>`}
        <div className="field">
          <label htmlFor="instr">Instruction <span className="eyebrow">required</span></label>
          <textarea id="instr" autoComplete="off"
                    placeholder="e.g. turn this into a 5-step build plan…"
                    aria-invalid=${instructionError} value=${instruction}
                    onChange=${e => { setInstruction(e.target.value); setInstructionError(false) }} />
          <span className="helper">Tell the agent what to do with the transcript and files.</span>
          ${instructionError && html`<span className="helper field-error">Write an instruction first.</span>`}
        </div>
        ${workflow === 'A' && html`
          <div className="field">
            <label htmlFor="engine">Transcript engine</label>
            <select id="engine" value=${engine} onChange=${e => setEngine(e.target.value)}>
              <option value="auto">auto — captions → Groq → offline</option>
              <option value="captions">captions only (free)</option>
              <option value="groq">Groq</option>
              <option value="groq-translate">Groq → English</option>
              <option value="local">offline</option>
            </select>
            <span className="helper">Used only in Workflow A.</span>
          </div>`}
        <div className="field">
          <label htmlFor="outputType">Deliverable</label>
          <select id="outputType" value=${outputType} onChange=${e => setOutputType(e.target.value)}>
            <option value="guide">Guide — numbered steps, prerequisites, verification</option>
            <option value="directive">Directive — operational policy with MUST / SHOULD</option>
            <option value="note">Note — source-referenced summary and takeaways</option>
            <option value="prompt">Prompt — downstream System / User pair</option>
          </select>
        </div>
      </fieldset>

      <fieldset className="form-group">
        <legend>Additional files</legend>
        <div className="field">
          <div className="drop" role="button" tabIndex="0" aria-label="Choose or drop files"
               onClick=${() => fileInput.current?.click()}
               onKeyDown=${e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileInput.current?.click() } }}
               onDragOver=${e => { e.preventDefault(); e.currentTarget.classList.add('hot') }}
               onDragLeave=${e => e.currentTarget.classList.remove('hot')}
               onDrop=${e => { e.preventDefault(); e.currentTarget.classList.remove('hot'); addFiles([...e.dataTransfer.files]) }}>
            <strong>Drop files here</strong> or click to browse · max 20 files / 50 MB total
          </div>
          <input ref=${fileInput} type="file" multiple hidden
                 onChange=${e => { addFiles([...e.target.files]); e.target.value = '' }} />
          <div className="chips">
            ${S.selectedFiles.map((file, index) => html`
              <div key=${file.name + file.size + index} className="chip">
                <span title=${file.name}>${file.name}</span><small>${(file.size / 1024).toFixed(0)}K</small>
                <button type="button" aria-label=${'Remove ' + file.name}
                        onClick=${() => { S.selectedFiles = S.selectedFiles.filter((_, i) => i !== index); notify() }}>×</button>
              </div>`)}
          </div>
          <span className="helper">PDFs, Word, Excel, slides, images, notes.</span>
        </div>
      </fieldset>

      <fieldset className="form-group">
        <legend>Options</legend>
        <div className="checks">
          ${workflow === 'A' && html`
            <div className="check-row">
              <input type="checkbox" id="isPlaylist" checked=${isPlaylist}
                     onChange=${e => setIsPlaylist(e.target.checked)} />
              <label htmlFor="isPlaylist">Input is a playlist</label>
            </div>`}
          ${workflow === 'A' && isPlaylist && html`
            <div className="check-sub">
              <label htmlFor="playlistMode">Playlist mode</label>
              <select id="playlistMode" value=${playlistMode}
                      onChange=${e => setPlaylistMode(e.target.value)}>
                <option value="parallel">parallel — up to 3 at once</option>
                <option value="sequential">1-by-1 — in order</option>
              </select>
            </div>`}
          <div className="check-row">
            <input type="checkbox" id="hermesFlavor" checked=${hermes}
                   onChange=${e => setHermes(e.target.checked)} />
            <label htmlFor="hermesFlavor">Hermes-ready output <span className="eyebrow">opt-in</span></label>
          </div>
          <span className="helper">Adds the Hermes vault / wiki setup contract when your instruction asks for one.</span>
          ${workflow === 'A' && html`
            <div className="check-row">
              <input type="checkbox" id="deep" checked=${deep}
                     onChange=${e => setDeep(e.target.checked)} />
              <label htmlFor="deep">Deep extraction (chunked) <span className="eyebrow">long videos</span></label>
            </div>`}
        </div>
      </fieldset>
    </div>
    <div className="action-bar">
      <button className="primary" type="button" disabled=${busy}
              aria-busy=${busy} onClick=${() => submit(false)}>
        ${busy ? 'Checking…' : 'Run workflow'}
      </button>
      ${duplicate && html`
        <button className="btn small" type="button" disabled=${busy}
                onClick=${() => submit(true)}>Redo anyway</button>`}
      <div id="msg" className=${S.noticeKind} role="status" aria-live="polite">${S.notice}</div>
      <span className="helper">Use <b>Stop</b> in the header to cancel at any stage.</span>
    </div>`
}
