// Job polling, live badge refresh, and stop handling.
import { $, S, api, post, say } from './shared.js'

let refreshCallback = () => {}
let finishCallback = () => {}
let streamStatus = ''
let refreshError = ''

export function onRefresh(fn) { refreshCallback = fn }
export function onFinish(fn) { finishCallback = fn }

function renderLiveStatus() {
  const el = $('liveStatus')
  if (!el) return
  const text = refreshError ? `Refresh failed: ${refreshError}` : streamStatus
  el.classList.toggle('hidden', !text)
  el.classList.toggle('live-error', Boolean(refreshError))
  el.classList.toggle('live-warning', Boolean(streamStatus) && !refreshError)
  el.textContent = text
  el.title = text
}

export function setLiveStreamStatus(text='') {
  streamStatus = text
  renderLiveStatus()
}

export function setJobStatus(text='', state='active') {
  const el = $('runStatus')
  if (!el) return
  el.className = 'pill run-status'
  if (!text) {
    el.classList.add('hidden')
    el.textContent = ''
    el.title = ''
    return
  }
  el.classList.add(`job-${state}`)
  el.classList.remove('hidden')
  el.textContent = text
  el.title = text
}

export async function jobsRefresh() {
  try {
    const [r, lib] = await Promise.all([api('/api/jobs'), api('/api/library')])
    if (r.ok === false) throw new Error(r.error || 'Job refresh failed')
    if (lib.ok === false) throw new Error(lib.error || 'Library refresh failed')
    S.jobs = (r.jobs || []).filter(j => j.state === 'running' || j.state === 'stopping')
    // Rows are only live if the underlying item data is refreshed, not just the badges.
    S.items = lib.items || []
    refreshError = ''
    renderLiveStatus()
    const btn = $('stopRun')
    btn.classList.toggle('hidden', !S.jobs.length && !S.jobId)
    btn.textContent = '■ Stop' + (S.jobs.length || (S.jobId ? 1 : 0))
    const active = S.jobs[0]
    if (active) {
      const progress = [...(active.log || [])].reverse()
        .find(line => line.startsWith('[progress] '))
      setJobStatus(progress ? progress.slice(11) : (active.state === 'stopping' ? 'Stopping…' : 'Running…'),
        active.state === 'stopping' ? 'stopping' : 'active')
    } else if (!S.jobId) {
      setJobStatus()
    }
    refreshCallback()
    if (S.jobId && !S.jobs.some(j => j.id === S.jobId)) {
      const v = await api('/api/job?id=' + encodeURIComponent(S.jobId))
      if (v.id && v.id !== S.finishedJob) {
        S.finishedJob = v.id; S.jobId = null
        finishCallback(v)
      }
    }
  } catch(e) {
    refreshError = e instanceof Error ? e.message : String(e)
    renderLiveStatus()
  }
}

export function startPolling() { setInterval(jobsRefresh, 1200) }

export async function stopRun(id) {
  const target = id || S.jobId || (S.jobs[0] && S.jobs[0].id)
  if (!target) { say('No active run to stop.', 'err'); return }
  say('Stopping…')
  const r = await post('/api/job/stop', {id:target})
  if (!r.ok) say('Stop failed: ' + r.error, 'err')
  jobsRefresh()
}

export function markStarted(r) {
  if (!r.ok) { say('Failed: ' + (r.reason || r.error || 'unknown error'), 'err'); return false }
  S.jobId = r.job; S.finishedJob = null
  setJobStatus('Starting…')
  say('Running… use Stop to cancel at any stage.')
  jobsRefresh()
  return true
}
