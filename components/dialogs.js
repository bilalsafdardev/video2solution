// React-rendered action menus and confirmations.
import {S, stageLabel} from './shared.js'

const {useEffect, useRef, useState} = window.React
const html = window.htm.bind(window.React.createElement)

export function positionMenu(anchor, width, height, viewportWidth, viewportHeight, margin=12) {
  let left = anchor.left
  if (left + width > viewportWidth - margin) left = anchor.right - width
  left = Math.max(margin, Math.min(left, viewportWidth - width - margin))
  let top = anchor.bottom + 4
  if (top + height > viewportHeight - margin) top = anchor.top - height - 4
  top = Math.max(margin, Math.min(top, viewportHeight - height - margin))
  return {left, top}
}

function entriesFor(menu, actions) {
  if (menu.kind === 'item') {
    const item = menu.item
    return [
      {label:'Select / open reader', action:() => actions.select(item.slug)},
      {label:'Rename title…', action:() => actions.rename('item', item.slug, item.title)},
      {label:'Hide this video', action:() => actions.hide(item.slug)},
      {label:'Playlist: group with parent', action:() => actions.group(item.slug)},
      {label:'Rerun whole process', action:() => actions.rerun(item.slug, 'all')},
      {label:'Rerun: transcribe only', action:() => actions.rerun(item.slug, 'transcribe')},
      {label:'Rerun: documents only', action:() => actions.rerun(item.slug, 'documents')},
      {label:'Rerun: deliverable only', action:() => actions.rerun(item.slug, 'prompt')},
      {label:'Remove from Library…', danger:true, action:() => actions.remove(item.slug)},
    ]
  }
  if (menu.kind === 'playlist') {
    return [
      {label:'Rename playlist…', action:() => actions.rename('playlist', menu.playlist, menu.title)},
      {label:'Filter to this playlist', action:() => actions.filterPlaylist(menu.playlist)},
      {label:'Hide entire playlist', action:() => actions.hidePlaylist(menu.playlist)},
      {label:'Rerun all in playlist', action:() => actions.rerunBatch(menu.playlist)},
      {label:'Remove playlist…', danger:true, action:() => actions.remove(menu.playlist)},
    ]
  }
  if (menu.kind === 'document') {
    return [
      {label:'Open document', action:() => actions.selectDoc(menu.doc.id)},
      {label:'Rename document…', action:() => actions.rename('document', menu.doc.id, menu.doc.name)},
    ]
  }
  if (menu.kind === 'group') {
    return [
      {label:'Rename group…', action:() => actions.rename('group', menu.group.id, menu.group.name)},
      {label:'Delete group…', danger:true, action:() => actions.deleteGroup(menu.group.id)},
    ]
  }
  if (menu.kind === 'mobile') {
    return [
      {label:'Manual', action:() => actions.openDrawer('manual')},
      {label:'Trash', action:() => actions.openDrawer('trash')},
    ]
  }
  if (menu.kind === 'badge') {
    const descriptions = {
      queued: 'Registered but not started. Use Rerun to begin.',
      transcribing: 'Video is being transcribed.',
      documents: 'Uploaded documents are being converted.',
      prompting: 'Building the selected deliverable.',
      ready: 'The deliverable is ready.',
      failed: 'The step failed; use the menu to rerun.',
      cancelled: 'You stopped the flow; state was kept.',
      removed: 'Moved to trash/.',
    }
    return Object.entries(S.badges.stages || {}).map(([key, value]) => ({
      label:`${value} — ${descriptions[key] || 'Library status.'}`,
    }))
  }
  return (menu.tags || []).map(label => ({label: String(label)}))
}

export function ActionMenu({menu, actions}) {
  const ref = useRef(null)
  const [position, setPosition] = useState(null)
  const entries = entriesFor(menu, actions)

  useEffect(() => {
    setPosition(null)
    const node = ref.current
    if (!node) return
    const rect = node.getBoundingClientRect()
    setPosition(positionMenu(menu.anchorRect, rect.width, rect.height,
                              window.innerWidth, window.innerHeight))
    const first = node.querySelector('button')
    first?.focus()
    const closeOutside = event => {
      if (!node.contains(event.target)) actions.closeMenu()
    }
    const closeOnEscape = event => {
      if (event.key === 'Escape') {
        event.preventDefault()
        actions.closeMenu()
        menu.anchor?.focus?.()
      }
    }
    document.addEventListener('pointerdown', closeOutside)
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('pointerdown', closeOutside)
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [menu, actions])

  if (!menu || !entries.length) return null
  return html`
    <div ref=${ref} className="menu" role="menu" aria-label="Actions"
         style=${{left:position ? position.left + 'px' : '0px',
                  top:position ? position.top + 'px' : '0px',
                  visibility:position ? 'visible' : 'hidden'}}>
      ${entries.map((entry, index) => html`
        <button key=${index} type="button" role="menuitem"
                style=${entry.danger ? {color:'var(--err)'} : {}}
                onClick=${() => {
                  actions.closeMenu()
                  entry.action?.()
                }}>${entry.label}</button>`)}
    </div>`
}

export function ConfirmationDialog({dialog, onResolve}) {
  const ref = useRef(null)
  const [instruction, setInstruction] = useState(dialog?.instruction || '')
  const [name, setName] = useState(dialog?.value || '')
  const [validationError, setValidationError] = useState('')

  useEffect(() => {
    if (!dialog) return
    setInstruction(dialog.instruction || '')
    setName(dialog.value || '')
    setValidationError('')
    const previous = document.activeElement
    const node = ref.current
    const focusable = () => [...node.querySelectorAll(
      'button:not(:disabled),textarea:not(:disabled),input:not(:disabled)')]
    focusable()[0]?.focus()
    const onKey = event => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onResolve(null)
      }
      if (event.key !== 'Tab') return
      const list = focusable()
      if (!list.length) { event.preventDefault(); return }
      const first = list[0], last = list[list.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault(); last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault(); first.focus()
      }
    }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      previous?.focus?.()
    }
  }, [dialog, onResolve])

  if (!dialog) return null
  const rerun = dialog.type === 'rerun'
  return html`
    <div className="modal-wrap" role="presentation"
         onMouseDown=${event => { if (event.target === event.currentTarget) onResolve(null) }}>
      <div ref=${ref} className="modal" role="dialog" aria-modal="true"
           aria-labelledby="modal-title">
        <h3 id="modal-title">${dialog.title}</h3>
        ${rerun ? html`
          <label htmlFor="rerun-stage">Stage</label>
          <input id="rerun-stage" type="text" readOnly value=${dialog.stageLabel} />
          <label htmlFor="rerun-instruction">Intention / instruction for this rerun</label>
          <textarea id="rerun-instruction" value=${instruction}
                    onChange=${event => setInstruction(event.target.value)} />
          <p>${dialog.batch
            ? 'A new intention will be saved for every selected item.'
            : 'Choose the saved intention or edit it for this rerun.'}</p>
          ${validationError && html`<p className="field-error" role="alert">${validationError}</p>`}
          <div className="actions">
            <button className="btn" type="button" onClick=${() => onResolve(null)}>Cancel</button>
            <button className="btn" type="button" onClick=${() => onResolve({reuse:true})}>
              Use stored intention
            </button>
            <button className="btn primary" type="button"
                    onClick=${() => {
                      if (!instruction.trim()) { setValidationError('Write an intention first.'); return }
                      onResolve({instruction:instruction.trim()})
                    }}>
              Run with this intention
            </button>
          </div>`
          : dialog.type === 'prompt' ? html`
          <label htmlFor="rename-value">${dialog.message}</label>
          <input id="rename-value" type="text" value=${name}
                 onChange=${event => setName(event.target.value)} />
          ${validationError && html`<p className="field-error" role="alert">${validationError}</p>`}
          <div className="actions">
            <button className="btn" type="button" onClick=${() => onResolve(null)}>Cancel</button>
            <button className="btn primary" type="button"
                    onClick=${() => {
                      if (!name.trim()) { setValidationError('Enter a name first.'); return }
                      onResolve(name.trim())
                    }}>${dialog.confirmLabel || 'Save'}</button>
          </div>`
          : html`
          <p>${dialog.message}</p>
          <div className="actions">
            <button className="btn" type="button" onClick=${() => onResolve(false)}>Cancel</button>
            <button className=${dialog.danger ? 'btn danger' : 'btn primary'} type="button"
                    onClick=${() => onResolve(true)}>${dialog.confirmLabel || 'Confirm'}</button>
          </div>`}
      </div>
    </div>`
}
