// Job polling, live badge refresh, and stop handling.
import { $, S, api, post, say } from './shared.js'

let refreshCallback = () => {}
let finishCallback = () => {}

export function onRefresh(fn) { refreshCallback = fn }
export function onFinish(fn) { finishCallback = fn }

export async function jobsRefresh() {
  try {
    const [r, lib] = await Promise.all([api('/api/jobs'), api('/api/library')])
    S.jobs = (r.jobs || []).filter(j => j.state === 'running' || j.state === 'stopping')
    // Rows are only live if the underlying item data is refreshed, not just the badges.
    S.items = lib.items || []
    const btn = $('stopRun')
    btn.classList.toggle('hidden', !S.jobs.length && !S.jobId)
    btn.textContent = '■ Stop' + (S.jobs.length || (S.jobId ? 1 : 0))
    refreshCallback()
    if (S.jobId && !S.jobs.some(j => j.id === S.jobId)) {
      const v = await api('/api/job?id=' + encodeURIComponent(S.jobId))
      if (v.id && v.id !== S.finishedJob) {
        S.finishedJob = v.id; S.jobId = null
        finishCallback(v)
      }
    }
  } catch(e) {}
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
  say('Running… use Stop to cancel at any stage.')
  jobsRefresh()
  return true
}
