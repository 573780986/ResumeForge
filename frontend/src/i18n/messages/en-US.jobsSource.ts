// SPDX-License-Identifier: Apache-2.0
/**
 * Job source (JSON API collection) view: `CandidateJobSourceView`.
 *
 * A source = a saved "request spec" (URL / method / headers / body + filters +
 * auto-collect switch). This bundle holds only the collection view and the
 * source form copy; the Job lead shell reuses `jobs.candidate.*`, and generic
 * actions (edit / delete / cancel / save) reuse `common.action.*`.
 */
const jobsSource = {
  "jobs.source.title": "Collect from API",
  "jobs.source.action.open": "Collect from API",
  "jobs.source.intro":
    "Save a recruiting API (request URL, method, headers, body), then click Collect now to drop the returned jobs into Job leads. Jobs already collected - including ones you deleted - are never imported twice.",
  "jobs.source.empty": "No APIs saved yet. Create one, or just use the built-in Guopin.",
  "jobs.source.new": "New source",
  "jobs.source.delete-confirm": "Delete this source?",
  "jobs.source.delete-note":
    "Only this API connection is removed. Job leads already collected stay, and jobs in the job square are untouched.",
  "jobs.source.deleted": "Deleted this source",
  "jobs.source.saved": "Source saved",
  "jobs.source.collecting": "Collecting…",
  "jobs.source.collect": "Collect now",
  "jobs.source.collect-done":
    "Collection done: {staged} new, {duplicate} duplicates skipped ({total} fetched)",
  "jobs.source.collect-failed": "Collection failed: {message}",
  "jobs.source.collect-partial": "Collection incomplete: {staged} new, reason: {message}",
  "jobs.source.last-run": "Last collected: {time}",
  "jobs.source.never-run": "Never collected",
  "jobs.source.last-failed": "Last failed",
  "jobs.source.auto-enabled": "Auto-collect daily",
  "jobs.source.auto-hint":
    "When on, opening the app collects once per day: if the last run was on an earlier date, it collects again on launch.",
  "jobs.source.form.name": "Source name",
  "jobs.source.form.name-placeholder": "e.g. Guopin - Chongqing backend",
  "jobs.source.form.kind": "API type",
  "jobs.source.form.url": "Request URL",
  "jobs.source.form.url-placeholder": "https://… API endpoint",
  "jobs.source.form.method": "Request method",
  "jobs.source.form.headers": "Headers (JSON object; leave empty for adapter defaults)",
  "jobs.source.form.body":
    "Body (JSON object; leave empty for adapter defaults - edit search here for filters)",
  "jobs.source.form.json-invalid": "Headers or body is not valid JSON - please check and retry",
  "jobs.source.form.name-required": "Please enter a source name",
  "jobs.source.form.save": "Save source",
  "jobs.source.form.title-create": "New source",
  "jobs.source.form.title-edit": "Edit source",
  "jobs.source.list-region": "Job source list",
  "jobs.source.auto-collected": "Auto-collection done: {staged} new Job leads",
  "jobs.source.auto-collected-none": "Auto-collection done: no new jobs",
} as const;

export default jobsSource;
