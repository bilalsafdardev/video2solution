// One selectable React tree for trashed items and their contained files.
import {S, api, say} from './shared.js'

const {useEffect, useMemo, useState} = window.React
const html = window.htm.bind(window.React.createElement)

function fmtBytes(value) {
  let bytes = Number(value) || 0
  if (bytes < 1024) return bytes + ' B'
  const units = ['KB', 'MB', 'GB']
  let index = 0
  bytes /= 1024
  while (bytes >= 1024 && index < units.length - 1) { bytes /= 1024; index++ }
  return bytes.toFixed(bytes >= 100 ? 0 : 1) + ' ' + units[index]
}

export function Trash({open, actions}) {
  const [data, setData] = useState(null)
  const [selected, setSelected] = useState(() => new Set())
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const files = data?.files || []
  const items = data?.items || []
  const fileMap = useMemo(() => new Map(files.map(file => [file.path, file])), [files])
  const candidatePaths = useMemo(() => new Set(
    (data?.candidates || []).map(candidate => candidate.path)), [data])

  const refresh = async () => {
    try {
      const result = await api('/api/trash')
      if (!result.ok) throw new Error(result.error || 'Could not load trash.')
      setData(result)
      setError('')
    } catch (err) {
      setError(err.message)
    }
  }

  useEffect(() => {
    if (open) refresh()
  }, [open, S.trashRevision])

  const toggleItem = (item, checked) => {
    setSelected(current => {
      const next = new Set(current)
      if (checked) {
        next.add(item.path)
        for (const path of next) {
          if (path !== item.path && path.startsWith(item.path + '/')) next.delete(path)
        }
      } else {
        next.delete(item.path)
      }
      return next
    })
  }

  const toggleFile = (file, parent) => {
    setSelected(current => {
      const next = new Set(current)
      if (next.has(parent.path)) {
        next.delete(parent.path)
        for (const sibling of files) {
          if (sibling.path.startsWith(parent.path + '/') && sibling.path !== file.path) {
            next.add(sibling.path)
          }
        }
        next.delete(file.path)
      } else if (next.has(file.path)) {
        next.delete(file.path)
      } else {
        next.add(file.path)
      }
      return next
    })
  }

  const selectedPaths = () => [...selected].filter(path =>
    ![...selected].some(parent => parent !== path && path.startsWith(parent + '/')))

  const purge = async dryRun => {
    if (!dryRun) {
      const confirmed = await actions.confirm({
        title: 'Purge auto-eligible files?',
        message: `${data?.candidates?.length || 0} file(s) eligible under the ${data?.settings?.max_age_hours || 24} h rule will be permanently deleted.`,
        confirmLabel: 'Purge permanently',
        danger: true,
      })
      if (!confirmed) return
    }
    setBusy(dryRun ? 'dry' : 'purge')
    try {
      const result = await api('/api/trash/purge', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({confirm: !dryRun, dry_run: dryRun}),
      })
      if (!result.ok) throw new Error(result.error || 'Trash action failed.')
      say(dryRun
        ? `Dry run: ${result.count} file(s) would be purged.`
        : `Purged ${result.count} file(s).`)
      await refresh()
    } catch (err) {
      say('Trash action failed: ' + err.message, 'err')
    } finally {
      setBusy('')
    }
  }

  const deleteSelected = async () => {
    const paths = selectedPaths()
    if (!paths.length) return
    const confirmed = await actions.confirm({
      title: 'Delete selected trash entries?',
      message: `${paths.length} selected item(s) and their contents will be permanently deleted. This cannot be undone.`,
      confirmLabel: 'Delete permanently',
      danger: true,
    })
    if (!confirmed) return
    setBusy('delete')
    try {
      const result = await api('/api/trash/purge', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({confirm: true, dry_run: false, paths}),
      })
      if (!result.ok) throw new Error(result.error || 'Delete failed.')
      const rejected = (result.removed || []).filter(row => row.error)
      say(rejected.length
        ? `Deleted ${result.count - rejected.length}; ${rejected.length} refused.`
        : `Deleted ${result.count} selected item(s).`, rejected.length ? 'err' : '')
      setSelected(new Set())
      await refresh()
    } catch (err) {
      say('Delete failed: ' + err.message, 'err')
    } finally {
      setBusy('')
    }
  }

  return html`
    <div className="panel-head">
      <h2>Trash</h2><span className="eyebrow">recoverable · 24 h purge</span>
    </div>
    <div className="trash-scroll">
      ${error && html`<div className="empty-state" role="alert">${error}</div>`}
      <div className="trash-summary">
        <div className="trash-stat"><b>${fmtBytes(data?.total_bytes || 0)}</b><span>in trash</span></div>
        <div className="trash-stat"><b>${data?.candidates?.length || 0}</b><span>auto-eligible files</span></div>
        <div className="trash-stat"><b>${items.length}</b><span>items</span></div>
        <div className="trash-note">
          Auto purge ${data?.settings?.enabled ? 'on' : 'off'} · ${data?.settings?.max_age_hours || 24} h ·
          ≥ ${fmtBytes(data?.settings?.min_bytes || 0)} or media
        </div>
      </div>
      <div className="trash-actions">
        <button className="btn small" type="button" disabled=${busy !== ''}
                onClick=${() => purge(true)}>${busy === 'dry' ? 'Checking…' : 'Dry run'}</button>
        <button className="btn small danger" type="button" disabled=${busy !== ''}
                onClick=${() => purge(false)}>${busy === 'purge' ? 'Purging…' : 'Purge eligible'}</button>
      </div>
      <div className="trash-actions">
        <button className="btn small" type="button" onClick=${() => setSelected(new Set(items.map(item => item.path)))}>
          Select all
        </button>
        <button className="btn small" type="button" onClick=${() => setSelected(new Set())}>Clear</button>
        <button className="btn small danger" type="button"
                disabled=${busy !== '' || selectedPaths().length === 0}
                onClick=${deleteSelected}>
          ${busy === 'delete' ? 'Deleting…' : `Delete selected${selectedPaths().length ? ` (${selectedPaths().length})` : ''}`}
        </button>
      </div>
      <div className="trash-h">Trashed items and files</div>
      <div className="trash-list">
        ${items.map(item => {
          const nested = item.is_dir
            ? files.filter(file => file.path.startsWith(item.path + '/'))
            : []
          const eligibleCount = nested.filter(file => candidatePaths.has(file.path)).length
          const file = fileMap.get(item.path)
          const checked = selected.has(item.path)
          return html`
            <div key=${item.path} className="trash-entry">
              <label className="trash-row pick">
                <input type="checkbox" checked=${checked}
                       aria-label=${'Select ' + item.name}
                       onChange=${event => toggleItem(item, event.target.checked)} />
                <div>
                  <span className="trash-name">${item.name}</span>
                  <span className="trash-meta">
                    ${item.is_dir ? `${item.files} files` : 'file'} · ${fmtBytes(item.bytes)}
                    ${eligibleCount ? ` · ${eligibleCount} auto-eligible` : ''}
                    ${file && candidatePaths.has(file.path) ? ' · auto-eligible' : ''}
                  </span>
                </div>
              </label>
              ${nested.map(child => html`
                <label key=${child.path} className="trash-row pick trash-child">
                  <input type="checkbox"
                         checked=${selected.has(child.path) || checked}
                         aria-label=${'Select ' + child.path.split('/').pop()}
                         onChange=${() => toggleFile(child, item)} />
                  <div>
                    <span className="trash-name">${child.path.slice(item.path.length + 1)}
                      ${candidatePaths.has(child.path) && html`<span className="trash-tag">auto</span>`}
                    </span>
                    <span className="trash-meta">
                      ${fmtBytes(child.bytes)} · ${child.age_hours} h ·
                      ${child.eligible ? 'auto-eligible' : 'not auto-eligible'}
                    </span>
                  </div>
                </label>`)}
            </div>`
        })}
        ${!items.length && html`<div className="trash-empty">Trash is empty.</div>`}
      </div>
    </div>`
}
