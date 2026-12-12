import { api, session } from '../api.js';
import { field, h, icon, option, put, svg, toast } from '../dom.js';
import { modeButton } from '../app.js';
import { socialSignIn, techBackdrop } from '../fx.js';

const ROLES = { candidate: 'CANDIDATE', recruiter: 'RECRUITER', admin: 'ADMIN' };
const TITLES = { candidate: 'Candidate portal', recruiter: 'Recruiter portal', admin: 'Administrator sign-in' };

export function landing(_p, ctx) {
  ctx.setPortal('public');

  /* ── left hero panel ─────────────────────────────────────────────────── */
  const hero = h('div', { class: 'lp-hero' },
    techBackdrop('candidate'),
    h('div', { class: 'lp-hero-inner' },
      h('div', { class: 'lp-logo' },
        h('div', { class: 'lp-logo-icon' },
          svg('svg', { class: 'lp-handshake-mark', width: 30, height: 30, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 1.7, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true', focusable: 'false' },
            svg('path', { d: 'm11 17 2 2a1 1 0 1 0 3-3' }),
            svg('path', { d: 'm14 14 2.5 2.5a1 1 0 1 0 3-3l-3.88-3.88a3 3 0 0 0-4.24 0l-.88.88a1 1 0 1 1-3-3l2.81-2.81a5.79 5.79 0 0 1 7.06-.87l.47.28a2 2 0 0 0 1.42.25L21 4' }),
            svg('path', { d: 'm21 3 1 11h-2' }),
            svg('path', { d: 'M3 3 2 14l6.5 6.5a1 1 0 1 0 3-3' }),
            svg('path', { d: 'M3 4h8' }),
            svg('circle', { cx: 3, cy: 4, r: 1, fill: '#85f5ad', stroke: 'none' }),
            svg('circle', { cx: 21, cy: 4, r: 1, fill: '#66d9ef', stroke: 'none' }))),
        h('div', null,
          h('div', { class: 'lp-logo-name' }, 'ProofHire'),
          h('div', { class: 'lp-logo-tag' }, 'VERIFIED SKILLS PLATFORM'))),
      h('div', { class: 'lp-kicker mono small' }, icon('code', 14), ' BUILD PROOF. GET HIRED.'),
      h('h1', { class: 'lp-headline' }, 'Your skills deserve more than a résumé.'),
      h('p', { class: 'lp-sub' }, 'Connect your work, earn a verified ProofScore, and let your code speak for itself.'),
      h('div', { class: 'lp-code-card card' },
        h('div', { class: 'lp-code-chrome' },
          h('span', { class: 'lp-dot red' }), h('span', { class: 'lp-dot yellow' }), h('span', { class: 'lp-dot green' }),
          h('span', { class: 'lp-code-url mono small' }, 'proofhire.verify.io')),
        h('pre', { class: 'lp-code mono' },
          h('code', null,
            h('span', { class: 'lp-code-dim' }, 'const '), 'talent = ', h('span', { class: 'lp-code-fn' }, 'await '), h('span', { class: 'lp-code-kw' }, 'verify'), '(work);\n',
            'talent.skills = [', h('span', { class: 'lp-code-str' }, '"React"'), ', ', h('span', { class: 'lp-code-str' }, '"TypeScript"'), '];\n',
            'talent.proofScore = ', h('span', { class: 'lp-code-num' }, '84'), ';\n\n',
            h('span', { class: 'lp-code-ok' }, '✓ evidence verified'))),
      )));

  /* ── right auth panel ─────────────────────────────────────────────────── */
  const ROLES_MAP = [
    { key: 'candidate', label: 'Candidate', icon: 'terminal' },
    { key: 'recruiter', label: 'Recruiter',  icon: 'building' },
    { key: 'admin',     label: 'Admin',      icon: 'shield' },
  ];

  let activeRole = 'candidate';
  const panel = h('div', { class: 'lp-auth-panel' });

  function drawPanel() {
    const tabs = h('div', { class: 'lp-role-tabs' },
      ...ROLES_MAP.map(({ key, label, icon: ic }) =>
        h('button', {
          class: 'lp-role-tab' + (key === activeRole ? ' active' : ''),
          type: 'button',
          'aria-pressed': key === activeRole,
          onclick: () => { activeRole = key; drawPanel(); },
        }, h('span', { class: 'lp-tab-icon' }, icon(ic, 15)), h('span', null, label))));

    const emailInput = h('input', { type: 'email', id: 'lp-email', placeholder: 'you@example.com', autocomplete: 'email', class: 'lp-input' });
    const passInput  = h('input', { type: 'password', id: 'lp-pass', placeholder: 'Enter your password', autocomplete: 'current-password', class: 'lp-input' });
    const errBox     = h('div', { class: 'err small', role: 'alert', style: 'color:var(--bad);min-height:16px;margin-bottom:4px' });
    let busy = false;

    async function doLogin(e) {
      e && e.preventDefault();
      if (busy) return;
      busy = true; errBox.textContent = ''; renderBtn();
      try {
        const role = activeRole.toUpperCase();
        const res = await api('POST', '/auth/login', { email: emailInput.value, password: passInput.value });
        if (res.user.role !== role) { errBox.textContent = `That account is not a ${activeRole} account.`; busy = false; renderBtn(); return; }
        session.set(res); ctx.afterAuth();
      } catch (err) { errBox.textContent = err.message; busy = false; renderBtn(); }
    }

    const signBtn = h('button', { class: 'btn lp-sign-btn', type: 'submit', onclick: doLogin });
    function renderBtn() { signBtn.disabled = busy; signBtn.textContent = busy ? 'Please wait…' : `Sign in as ${activeRole} ›`; }
    renderBtn();

    const form = h('form', { onsubmit: doLogin, novalidate: true },
      h('label', { class: 'lp-label', for: 'lp-email' }, 'Work email'),
      h('div', { class: 'lp-input-wrap' },
        h('svg', { class: 'lp-input-icon', width: 14, height: 14, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 2 },
          h('rect', { x: 2, y: 4, width: 20, height: 16, rx: 2 }), h('path', { d: 'M2 7l10 7 10-7' })),
        emailInput),
      h('div', { class: 'lp-label-row' },
        h('label', { class: 'lp-label', for: 'lp-pass' }, 'Password'),
        h('a', { href: `#/login/${activeRole}`, class: 'lp-forgot' }, 'Forgot password?')),
      h('div', { class: 'lp-input-wrap' },
        h('svg', { class: 'lp-input-icon', width: 14, height: 14, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 2 },
          h('rect', { x: 3, y: 11, width: 18, height: 11, rx: 2 }), h('path', { d: 'M7 11V7a5 5 0 0 1 10 0v4' })),
        passInput),
      errBox,
      signBtn,
      h('p', { class: 'lp-new-here small' },
        'New to ProofHire? ',
        h('a', { href: `#/register/${activeRole}` }, 'Create an account')));

    put(panel,
      h('div', { class: 'lp-auth-inner' },
        h('div', { class: 'mono small lp-welcome-tag' }, 'WELCOME TO PROOFHIRE'),
        h('h2', { class: 'lp-auth-title' }, 'Sign in to your workspace'),
        h('p', { class: 'lp-auth-sub mute small' }, 'Choose how you use ProofHire to continue.'),
        tabs, form,
        activeRole !== 'admin' && socialSignIn({ role: activeRole.toUpperCase(), mode: 'login', enabled: ctx.meta.oauth }),
        h('p', { class: 'lp-terms small mute' }, 'By continuing, you agree to our Terms and Privacy Policy.')));

    setTimeout(() => emailInput.focus(), 50);
  }

  drawPanel();

  return h('div', { class: 'lp-split' }, hero, panel);
}

export function auth(mode) {
  return async (params, ctx) => {
    const key = params.role;
    if (!ROLES[key] || (mode === 'register' && key === 'admin')) { ctx.navigate('#/'); return h('div'); }
    ctx.setPortal(key);
    const role = ROLES[key];
    let errors = {}, formError = location.hash.includes('oauth_error=') ? 'Google or Apple sign-in could not be completed. Please try again.' : '', busy = false, focusBad = false;
    const data = { name: '', email: '', password: '', company: '', field: (ctx.meta.fields || [])[0] };
    const wrap = h('div', { class: 'auth-wrap' });

    async function submit(e) {
      e && e.preventDefault();
      if (busy) return;
      const local = {};
      if (mode === 'register' && data.name.trim().length < 2) local.name = 'Enter your full name.';
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(data.email.trim())) local.email = 'Enter a valid email address.';
      if (!data.password) local.password = 'Enter your password.';
      else if (mode === 'register' && data.password.length < 8) local.password = 'Password must be at least 8 characters.';
      if (mode === 'register' && role === 'RECRUITER' && data.company.trim().length < 2) local.company = 'Enter your company name.';
      if (Object.keys(local).length) { errors = local; formError = ''; focusBad = true; return draw(); }
      busy = true; errors = {}; formError = ''; draw();
      try {
        const res = mode === 'login' ? await api('POST', '/auth/login', { email: data.email, password: data.password })
          : await api('POST', '/auth/register', { ...data, role });
        if (res.user.role !== role) { formError = `That account is not a ${key} account.`; busy = false; return draw(); }
        session.set(res);
        ctx.afterAuth();
      } catch (err) {
        busy = false;
        const f = err.details && err.details.field;
        if (f) errors[f] = err.message; else formError = err.message;
        draw();
      }
    }
    const input = (id, label, type, extra = {}) => field(label, h('input', { id, type, value: data[id], required: true, autocomplete: extra.ac, maxlength: extra.max,
      oninput: (e) => { data[id] = e.target.value; } }), { id, error: errors[id], help: extra.help });

    function draw() {
      const form = h('form', { onsubmit: submit, novalidate: true },
        mode === 'register' && input('name', 'Full name', 'text', { ac: 'name', max: 80 }),
        input('email', 'Email', 'email', { ac: 'email', max: 254 }),
        input('password', 'Password', 'password', { ac: mode === 'login' ? 'current-password' : 'new-password', help: mode === 'register' ? 'At least 8 characters.' : null }),
        mode === 'register' && role === 'RECRUITER' && input('company', 'Company', 'text', { ac: 'organization', max: 80 }),
        mode === 'register' && role === 'CANDIDATE' && field('Your tech role', h('select', { id: 'field', onchange: (e) => { data.field = e.target.value; } },
          Object.entries(ctx.meta.role_groups || { Roles: ctx.meta.fields || [] }).map(([grp, list]) => h('optgroup', { label: grp }, list.map((f) => option(f, f, f === data.field))))), { id: 'field', help: 'Pick the role you are applying for. Your standardised assessment follows the nearest skills track.' }),
        formError && h('div', { class: 'field invalid' }, h('div', { class: 'err', role: 'alert' }, formError)),
        h('button', { class: 'btn', type: 'submit', style: 'width:100%;justify-content:center', disabled: busy }, busy ? 'Please wait...' : mode === 'login' ? 'Log in' : 'Create account'));
      const social = key !== 'admin' && socialSignIn({ role, mode, extras: () => ({ company: data.company, field: data.field }), enabled: ctx.meta.oauth });
      const alt = key !== 'admin' && h('p', { class: 'small mute', style: 'text-align:center;margin-top:16px' }, mode === 'login' ? 'New here? ' : 'Already have an account? ',
        h('a', { href: `#/${mode === 'login' ? 'register' : 'login'}/${key}` }, mode === 'login' ? 'Create an account' : 'Log in'));
      put(wrap, techBackdrop(key), h('div', { class: 'card auth-card glass' },
        h('div', { class: 'row between', style: 'margin-bottom:14px' }, h('a', { href: '#/', class: 'small mute' }, '← Back'), modeButton()),
        h('div', { class: 'mono small', style: 'color:var(--accent);text-transform:uppercase' }, TITLES[key]),
        h('h1', { style: 'margin:4px 0 18px' }, mode === 'login' ? 'Log in' : 'Create account'), form, social, alt));
      const bad = wrap.querySelector('[aria-invalid="true"]');
      if (bad && focusBad) { bad.focus(); focusBad = false; }
      else { const first = wrap.querySelector('input'); if (first && !busy && !wrap.dataset.focused) { first.focus(); wrap.dataset.focused = '1'; } }
    }
    draw();
    return wrap;
  };
}

export async function oauthComplete(_params, ctx) {
  // The provider callback sends a short-lived HttpOnly handoff cookie. Remove the
  // callback fragment immediately so a refresh cannot replay the exchange.
  history.replaceState(null, '', location.pathname + location.search);
  try {
    const identity = await api('POST', '/auth/oauth/complete', {});
    session.set(identity);
    await ctx.afterAuth();
  } catch (err) {
    toast(err.message || 'Sign-in could not be completed. Please try again.', { error: true });
    ctx.navigate('#/');
  }
  return h('div', { class: 'auth-wrap', role: 'status' }, 'Completing sign-in…');
}

