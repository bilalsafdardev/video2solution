// Job polling and live status shared by the React tree.
import { S, api, post, say, notify } from './shared.js'

let finishCallback = () => {}
let pollingTimer = null

export function onFinish(fn) { finishCallback = fn }

export function setLiveStreamStatus(text='') {
  S.liveStatus = text
  S.refreshError = ''
  notify()
}

export function setJobStatus(text='', state='active') {
  S.runStatus = text ? {text, state} : null
  notify()
}

export async function jobsRefresh() {
  try {
    const [jobs, library] = await Promise.all([api('/api/jobs'), api('/api/library')])
    if (jobs.ok === false) throw new Error(jobs.error || 'Job refresh failed')
    if (library.ok === false) throw new Error(library.error || 'Library refresh failed')
    S.jobs = (jobs.jobs || []).filter(job =>
      job.state === 'running' || job.state === 'stopping')
    S.items = library.items || []
    S.refreshError = ''
    const active = S.jobs[0]
    if (active) {
      const progress = [...(active.log || [])].reverse()
        .find(line => line.startsWith('[progress] '))
      S.runStatus = {
        text: progress ? progress.slice(11)
          : active.state === 'stopping' ? 'Stopping…' : 'Running…',
        state: active.state === 'stopping' ? 'stopping' : 'active',
      }
    } else if (!S.jobId) {
      S.runStatus = null
    }
    notify()
    if (S.jobId && !S.jobs.some(job => job.id === S.jobId)) {
      const finished = await api('/api/job?id=' + encodeURIComponent(S.jobId))
      if (finished.id && finished.id !== S.finishedJob) {
        S.finishedJob = finished.id
        S.jobId = null
        notify()
        await finishCallback(finished)
      }
    }
  } catch (error) {
    S.refreshError = error instanceof Error ? error.message : String(error)
    notify()
  }
}

export function startPolling() {
  if (!pollingTimer) pollingTimer = setInterval(jobsRefresh, 1200)
  return () => {
    if (pollingTimer) clearInterval(pollingTimer)
    pollingTimer = null
  }
}

export async function stopRun(id) {
  const target = id || S.jobId || S.jobs[0]?.id
  if (!target) { say('No active run to stop.', 'err'); return }
  say('Stopping…')
  const result = await post('/api/job/stop', {id: target})
  if (!result.ok) say('Stop failed: ' + result.error, 'err')
  await jobsRefresh()
}

export function markStarted(result) {
  if (!result.ok) {
    say('Failed: ' + (result.reason || result.error || 'unknown error'), 'err')
    return false
  }
  S.jobId = result.job
  S.finishedJob = null
  setJobStatus('Starting…')
  say('Running… use Stop to cancel at any stage.')
  jobsRefresh()
  return true
}
