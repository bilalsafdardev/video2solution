// The single React tree for the shell, library, drawers, live status and dialogs.
import {S, subscribe, runSummary} from './shared.js'
import {LibraryApp} from './react-library.js'
import {Intake} from './intake.js'
import {Reader} from './reader.js'
import {Manual} from './manual.js'
import {Trash} from './trash.js'
import {ActionMenu, ConfirmationDialog} from './dialogs.js'

const {useEffect, useState} = window.React
const html = window.htm.bind(window.React.createElement)
const FOCUSABLE = 'a[href],button:not(:disabled),input:not(:disabled):not([type="hidden"]),select:not(:disabled),textarea:not(:disabled),[tabindex]:not([tabindex="-1"])'

function useStore() {
  const [, force] = useState(0)
  useEffect(() => subscribe(() => force(value => value + 1)), [])
}

function Drawer({name, label, open, onClose, children, className=''}) {
  return html`
    <div className=${`drawer ${className} ${open ? 'open' : ''}`}
         id=${name + 'Drawer'} role="dialog" aria-modal="true"
         aria-label=${label} aria-hidden=${!open}
         onMouseDown=${event => {
           if (event.target === event.currentTarget) onClose()
         }}>
      ${open && html`
        <button className="drawer-close" type="button" aria-label=${'Close ' + label}
                id=${'close' + name[0].toUpperCase() + name.slice(1)}
                onClick=${onClose}>✕</button>`}
      ${children}
    </div>`
}

export function ReactApp({actions}) {
  useStore()

  useEffect(() => {
    if (!S.drawer) return
    const previous = document.activeElement
    const drawer = document.getElementById(S.drawer + 'Drawer')
    if (!drawer) return
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const closeButton = drawer.querySelector('.drawer-close')
    closeButton?.focus()
    const onKey = event => {
      if (event.key === 'Escape') {
        event.preventDefault()
        actions.closeDrawer()
        return
      }
      if (event.key !== 'Tab') return
      const focusable = [...drawer.querySelectorAll(FOCUSABLE)]
        .filter(element => element.getClientRects().length > 0)
      if (!focusable.length) { event.preventDefault(); return }
      const first = focusable[0], last = focusable[focusable.length - 1]
      if (event.shiftKey && (document.activeElement === first || document.activeElement === drawer)) {
        event.preventDefault(); last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault(); first.focus()
      }
    }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = previousOverflow
      const target = S.drawerTrigger || previous
      if (target instanceof HTMLElement && target.isConnected) target.focus()
    }
  }, [S.drawer, actions])

  const summary = runSummary(S.items)
  const liveMessage = S.refreshError ? `Refresh failed: ${S.refreshError}` : S.liveStatus
  const stopVisible = S.jobs.length > 0 || Boolean(S.jobId)
  const stopCount = S.jobs.length || (S.jobId ? 1 : 0)

  return html`
    <a className="skip-link" href="#main">Skip to content</a>
    <header>
      <img className="brand-logo" src="/static/assets/md-it-logo.svg" alt=".md IT" width="128" height="32" />
      <h1 className="sr-only">video2solution</h1>
      <div className="spacer"></div>
      <span className="pill counts" role="status" aria-live="polite">
        ${summary.runs} ${summary.runs === 1 ? 'run' : 'runs'}${summary.active ? ` · ${summary.active} active` : ''}
      </span>
      ${S.runStatus && html`
        <span className=${`pill run-status job-${S.runStatus.state}`}
              role="status" aria-live="polite" title=${S.runStatus.text}>
          ${S.runStatus.text}
        </span>`}
      ${liveMessage && html`
        <span className=${`pill ${S.refreshError ? 'live-error' : 'live-warning'}`}
              role="status" aria-live="polite" title=${liveMessage}>${liveMessage}</span>`}
      <nav className="desktop-actions">
        <button className="btn" type="button" onClick=${() => actions.openDrawer('manual')}>Manual</button>
        <button className="btn danger" type="button" onClick=${() => actions.openDrawer('trash')}>Trash</button>
      </nav>
      <button className="btn mobile-menu-btn" type="button" aria-label="More actions"
              onClick=${e => actions.openMenu(e, {kind:'mobile'})}><span aria-hidden="true">⋯</span></button>
      <button className="btn primary" type="button" onClick=${() => actions.openDrawer('intake', {workflow:'A'})}>＋ New run</button>
      ${stopVisible && html`
        <button className="btn danger" type="button" aria-label="Stop active run"
                onClick=${() => actions.stopRun()}>■ Stop ${stopCount}</button>`}
    </header>

    <main id="main" tabIndex="-1">
      <section className="panel library" id="library">
        <${LibraryApp} actions=${actions} />
      </section>
    </main>

    <${Drawer} name="intake" label="New run" open=${S.drawer === 'intake'}
               onClose=${actions.closeDrawer}>
      <section className="panel intake"><${Intake} key=${S.intakeWorkflow} actions=${actions} /></section>
    <//>
    <${Drawer} name="reader" label="Reader" open=${S.drawer === 'reader'}
               onClose=${actions.closeReader} className="reader-drawer">
      <section className="panel reader"><${Reader} actions=${actions} /></section>
    <//>
    <${Drawer} name="manual" label="Manual" open=${S.drawer === 'manual'}
               onClose=${actions.closeDrawer} className="manual-drawer">
      <section className="panel manual"><${Manual} open=${S.drawer === 'manual'} /></section>
    <//>
    <${Drawer} name="trash" label="Trash" open=${S.drawer === 'trash'}
               onClose=${actions.closeDrawer} className="trash-drawer">
      <section className="panel trash">
        <${Trash} open=${S.drawer === 'trash'} actions=${actions} />
      </section>
    <//>

    ${S.menu && html`<${ActionMenu} menu=${S.menu} actions=${actions} />`}
    ${S.dialog && html`
      <${ConfirmationDialog} dialog=${S.dialog} onResolve=${actions.resolveDialog} />`}`
}

export function mountReactApp(actions) {
  const container = document.getElementById('app')
  if (!container) throw new Error('React app root is missing')
  const root = window.ReactDOM.createRoot(container)
  root.render(html`<${ReactApp} actions=${actions} />`)
  return root
}
