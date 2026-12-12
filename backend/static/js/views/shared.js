import { api } from '../api.js';
import { askReason, h, icon, option, put, toast } from '../dom.js';
import { chips, empty } from '../components.js';

const APP_LABEL = { PENDING: 'Applied', ACCEPTED: 'Accepted', REJECTED: 'Declined', WITHDRAWN: 'Withdrawn' };
const APP_CHIP = { PENDING: 'grey', ACCEPTED: '', REJECTED: 'bad', WITHDRAWN: 'grey' };

// Candidate applies to a posted role (optional note). One application per job.
async function applyToJob(job, reload) {
  const note = await askReason({ title: `Apply for ${job.title}`, text: `Send your application to ${job.company}. Add a short note to stand out, or leave it blank.`, label: 'Note (optional)', confirm: 'Apply', required: false, maxLen: 1000, placeholder: 'Why you are a great fit (optional)' });
  if (note === null) return;
  try { await api('POST', `/candidate/jobs/${job.id}/apply`, { message: note }); toast('Application sent. The recruiter will be in touch.'); reload(); }
  catch (e) { toast(e.message, { error: true }); }
}

// Candidate sends a direct message to the recruiter who posted the job.
async function messageRecruiter(job, reload) {
  const msg = await askReason({ title: `Message ${job.company}`, text: `Send a message to the recruiter who posted “${job.title}”.`, label: 'Your message', confirm: 'Send', required: true, minLen: 10, maxLen: 1000, placeholder: 'Introduce yourself and say why you are interested' });
  if (msg === null) return;
  try { await api('POST', `/candidate/jobs/${job.id}/message`, { message: msg }); toast('Message sent to the recruiter.'); }
  catch (e) { toast(e.message, { error: true }); }
}

export function jobCards(jobs, { showMatch = false, actions = false, reload = null } = {}) {
  if (!jobs.length) return empty('No job listings match these filters.');
  return h('div', { class: 'stack' }, jobs.map((j) => h('article', { class: 'card card-body' },
    h('div', { class: 'row between' }, h('div', null, h('h2', null, j.title), h('div', { class: 'small mute' }, `${j.company}${j.location ? ' - ' + j.location : ''} - ${j.field}`)),
      showMatch && j.match != null && h('span', { class: 'chip ' + (j.match >= 60 ? '' : 'grey'), title: 'Share of the job\'s skills that appear on your profile' }, `${j.match}% skill match`)),
    h('p', { style: 'margin:10px 0' }, j.description), chips(j.skills),
    actions && h('div', { class: 'row', style: 'margin-top:14px;gap:8px;flex-wrap:wrap' },
      j.applied
        ? h('span', { class: 'chip ' + (APP_CHIP[j.applied] || 'grey') }, icon(j.applied === 'ACCEPTED' ? 'check' : 'clock', 12), APP_LABEL[j.applied] || j.applied)
        : h('button', { class: 'btn', type: 'button', onclick: () => applyToJob(j, reload) }, icon('check', 14), 'Apply'),
      h('button', { class: 'btn ghost', type: 'button', onclick: () => messageRecruiter(j, reload) }, icon('message', 14), 'Message recruiter')))));
}

export async function jobBrowser(ctx, { showMatch, actions = false }) {
  const root = h('div'), list = h('div');
  const state = { field: '', q: '' };
  async function load() {
    const qs = new URLSearchParams(); if (state.field) qs.set('field', state.field); if (state.q) qs.set('q', state.q);
    const jobs = await api('GET', '/jobs?' + qs);
    put(list, jobCards(jobs, { showMatch, actions, reload: load }));
  }
  let t;
  root.append(h('div', { class: 'row', style: 'margin-bottom:16px' },
    h('div', { class: 'grow' }, h('label', { for: 'jq', class: 'sr-only' }, 'Search jobs'), h('input', { id: 'jq', type: 'search', placeholder: 'Search title, company or description', oninput: (e) => { state.q = e.target.value; clearTimeout(t); t = setTimeout(load, 250); } })),
    h('div', null, h('label', { for: 'jf', class: 'sr-only' }, 'Field'), h('select', { id: 'jf', onchange: (e) => { state.field = e.target.value; load(); } }, option('', 'All fields'), ctx.meta.fields.map((f) => option(f, f))))), list);
  await load();
  return root;
}
