"""Self-contained view of the local objective queue and browser-based provider logins."""
from html import escape

from .model_selector import get_selection_policy_snapshot
from .objectives import list_recent

APP_JS = r"""(function(){
  const root = document.getElementById('auth-cards');
  const csrf = document.querySelector('meta[name="csrf-token"]')?.content || '';
  if (!root) return;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  async function api(url, opts) {
    const headers = {'Accept':'application/json', ...(opts && opts.headers ? opts.headers : {})};
    if (opts && opts.method === 'POST') headers['X-Rebbeca-CSRF'] = csrf;
    const r = await fetch(url, {credentials:'same-origin', cache:'no-store', ...opts, headers});
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || ('HTTP ' + r.status));
    return d;
  }
  async function load() {
    const snap = await api('/api/v1/auth/providers');
    const provs = snap.providers || {};
    const sessions = snap.sessions || {};
    root.innerHTML = Object.values(provs).map(p => {
      if (p.kind === 'secret') {
        return `<div class="card">
          <div class="row-top"><strong>${esc(p.label)}</strong><span class="badge ${p.configured ? 'ok' : ''}">${p.configured ? 'Configured (' + esc(p.sha12) + ')' : 'Not set'}</span></div>
          <form class="key-form" data-p="${esc(p.provider)}">
            <input type="password" name="secret" placeholder="Enter credential" required autocomplete="new-password">
            <button type="submit">Save</button>
            ${p.configured ? `<button type="button" data-del="${esc(p.provider)}">Remove</button>` : ''}
          </form>
        </div>`;
      }
      const s = sessions[p.provider];
      return `<div class="card">
        <div class="row-top"><strong>${esc(p.label)}</strong><span class="badge ${p.installed ? 'ok' : ''}">${p.installed ? 'CLI available' : 'Optional CLI'}</span></div>
        <div><button type="button" data-start="${esc(p.provider)}" ${p.installed ? '' : 'disabled'}>Sign in from browser</button></div>
        ${s && s.status && s.status !== 'IDLE' ? `<div class="flow">
          <span>${esc(s.status)}: ${esc(s.message || '')}</span>
          ${s.auth_url ? `<a href="${esc(s.auth_url)}" target="_blank" rel="noopener noreferrer">Open login page</a>` : ''}
          ${s.user_code ? `<code>${esc(s.user_code)}</code>` : ''}
          ${s.needs_code_input && (s.status === 'STARTING' || s.status === 'WAITING_AUTH') ? `<form data-code="${esc(p.provider)}"><input type="text" name="code" placeholder="Authorization code" required><button type="submit">Submit</button></form>` : ''}
        </div>` : ''}
      </div>`;
    }).join('');
    root.querySelectorAll('.key-form').forEach(f => f.addEventListener('submit', async e => {
      e.preventDefault();
      await api('/api/v1/auth/save-key', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({provider:f.dataset.p, secret:f.elements.secret.value})});
      load();
    }));
    root.querySelectorAll('[data-del]').forEach(b => b.addEventListener('click', async () => {
      await api('/api/v1/auth/delete-key', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({provider:b.dataset.del})});
      load();
    }));
    root.querySelectorAll('[data-start]').forEach(b => b.addEventListener('click', async () => {
      await api('/api/v1/auth/start', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({provider:b.dataset.start})});
      setTimeout(load, 800);
    }));
    root.querySelectorAll('[data-code]').forEach(f => f.addEventListener('submit', async e => {
      e.preventDefault();
      await api('/api/v1/auth/submit-code', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({provider:f.dataset.code, code:f.elements.code.value})});
      setTimeout(load, 600);
    }));
  }
  const agRoot = document.getElementById('agents-panel');
  if (agRoot) {
    let selected = 'general';
    async function loadAgents() {
      const d = await api('/api/agents');
      const items = d.agents || [];
      const provs = d.available_providers || [];
      const fmtProv = ag => {
        const list = Array.isArray(ag && ag.allowed_providers) ? ag.allowed_providers : ['all'];
        if (!list.length || list.includes('all')) return 'All AIs (auto)';
        return list.map(id => (provs.find(p => p.id === id) || {}).short_label || id).join(' + ');
      };
      if (!items.some(x => x.id === selected) && items.length) selected = items[0].id;
      const curAg = items.find(x => x.id === selected) || items[0] || {};
      const th = await api('/api/chat?agent=' + encodeURIComponent(selected));
      const msgs = th.messages || [];
      const curProvs = Array.isArray(curAg.allowed_providers) && curAg.allowed_providers.length ? curAg.allowed_providers : ['all'];
      const curMode = curProvs.includes('all') ? 'all' : (curProvs.length === 1 ? 'single' : 'custom');
      agRoot.innerHTML = `<div class="grid">
        <div class="card">
          <strong>Agents (${items.length})</strong>
          <div class="flow">${items.map(a => `<button type="button" data-sel="${esc(a.id)}" ${a.id===selected?'style="border:2px solid #2ea043"':''}>[${esc(a.icon)}] ${esc(a.name)} · ${esc(fmtProv(a))} (${esc(a.message_count||0)})</button>`).join('')}</div>
        </div>
        <div class="card">
          <strong>Thread: ${esc(curAg.name || selected)} (${esc(fmtProv(curAg))})</strong>
          <div class="flow">${msgs.length ? msgs.map(m => `<div><code>${esc(m.role)}</code>: ${esc(m.content)}</div>`).join('') : '<em>Isolated thread ready.</em>'}</div>
          <form id="ag-chat-form"><input type="text" name="text" placeholder="Message selected agent" required><button type="submit">Send</button></form>
        </div>
        <div class="card">
          <strong>Agent AI Routing (${esc(curAg.name || selected)})</strong>
          <form id="ag-cfg-form" class="flow">
            <select name="mode" id="ag-cfg-mode">
              <option value="all"${curMode==='all'?' selected':''}>All AIs (automatic)</option>
              <option value="single"${curMode==='single'?' selected':''}>Single AI</option>
              <option value="custom"${curMode==='custom'?' selected':''}>Multiple AIs</option>
            </select>
            <select name="single" id="ag-cfg-single" style="display:${curMode==='single'?'block':'none'}">
              ${provs.map(p => `<option value="${esc(p.id)}"${curProvs[0]===p.id?' selected':''}>${esc(p.label)}</option>`).join('')}
            </select>
            <div id="ag-cfg-custom" style="display:${curMode==='custom'?'flex':'none'};flex-direction:column;gap:.25rem">
              ${provs.map(p => `<label><input type="checkbox" class="ag-cfg-chk" value="${esc(p.id)}"${(curProvs.includes('all')||curProvs.includes(p.id))?' checked':''}> ${esc(p.label)}</label>`).join('')}
            </div>
            <input type="text" name="model" value="${esc(curAg.model_preference || 'auto')}" placeholder="auto">
            <button type="submit">Save AI Config</button>
          </form>
        </div>
      </div>`;
      agRoot.querySelectorAll('[data-sel]').forEach(b => b.addEventListener('click', () => { selected = b.dataset.sel; loadAgents(); }));
      const modeEl = document.getElementById('ag-cfg-mode');
      const singleEl = document.getElementById('ag-cfg-single');
      const customEl = document.getElementById('ag-cfg-custom');
      if (modeEl) modeEl.addEventListener('change', () => {
        singleEl.style.display = modeEl.value === 'single' ? 'block' : 'none';
        customEl.style.display = modeEl.value === 'custom' ? 'flex' : 'none';
      });
      const cfgForm = document.getElementById('ag-cfg-form');
      if (cfgForm) cfgForm.addEventListener('submit', async e => {
        e.preventDefault();
        let allowed = ['all'];
        if (modeEl.value === 'single') allowed = [singleEl.value];
        else if (modeEl.value === 'custom') {
          allowed = [...agRoot.querySelectorAll('.ag-cfg-chk:checked')].map(c => c.value);
          if (!allowed.length) return;
        }
        await api('/api/agents', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({action:'update', id:selected, allowed_providers:allowed, model_preference:cfgForm.elements.model.value.trim()||'auto'})});
        loadAgents();
      });
      const cf = document.getElementById('ag-chat-form');
      if (cf) cf.addEventListener('submit', async e => {
        e.preventDefault();
        await api('/api/chat', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({agent_id:selected, text:cf.elements.text.value})});
        loadAgents();
      });
    }
    loadAgents().catch(() => {});
  }
  load().catch(() => {});
})();
"""


def render(core, language="es", csrf_token=""):
    if language == "es":
        heading, project, status, empty = "Objetivos de Rebbeca", "Proyecto", "Estado", "Aún no hay objetivos."
        ag_heading = "Agentes especializados (hilos separados)"
        auth_heading = "Proveedores y credenciales (sin CLI)"
        ms_heading = "Selección autónoma de modelo, variante y esfuerzo"
        states = {"pending": "Pendiente", "verified": "Verificado", "failed": "Fallido"}
    else:
        heading, project, status, empty = "Rebbeca objectives", "Project", "Status", "No objectives yet."
        ag_heading = "Specialized Agents (Isolated Threads)"
        auth_heading = "Provider Logins & Credentials (Web UI)"
        ms_heading = "Autonomous Model, Variant & Effort Selection"
        states = {"pending": "Pending", "verified": "Verified", "failed": "Failed"}
    rows = "".join(
        f'<tr><td><code>{escape(row["id"])}</code></td><td>{escape(row["project"])}</td>'
        f'<td>{states[row["state"]]}</td></tr>' for row in list_recent(core)
    )
    content = (f'<div class="table" tabindex="0" role="region" aria-label="{heading}"><table>'
               f'<thead><tr><th scope="col">ID</th><th scope="col">{project}</th>'
               f'<th scope="col">{status}</th></tr></thead><tbody>{rows}</tbody></table></div>'
               if rows else f"<p>{empty}</p>")
    csrf_meta = f'<meta name="csrf-token" content="{escape(csrf_token)}">\n' if csrf_token else ""
    auth_block = (f'<section aria-label="{ag_heading}"><h2>{ag_heading}</h2><div id="agents-panel"></div></section>\n' + f'<section aria-label="{auth_heading}"><h2>{auth_heading}</h2><div id="auth-cards" class="grid"></div></section>\n') if csrf_token else ""
    script_tag = '<script src="/app.js" defer></script>\n' if csrf_token else ""
    pol = get_selection_policy_snapshot()
    band_cards = "".join(
        f'<div class="card"><div class="row-top"><strong>{escape(b)}</strong>'
        f'<span class="badge ok">{escape(info["variant"])} / {escape(info["effort"])}</span></div>'
        f'<div class="flow">Score {escape(info["score_range"])}</div></div>'
        for b, info in pol["bands"].items()
    )
    ms_block = (
        f'<section aria-label="{ms_heading}"><h2>{ms_heading}</h2>'
        f'<p>Codex: <strong>{pol["codex_models_count"]}</strong> · '
        f'Antigravity: <strong>{pol["antigravity_models_count"]}</strong></p>'
        f'<div class="grid">{band_cards}</div></section>\n'
    )
    return f"""<!doctype html>
<html lang="{language}">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{csrf_meta}<title>{heading}</title>
<style>
:root {{ color-scheme: light dark; font-family: system-ui, sans-serif }}
body {{ max-width: 62rem; margin: auto; padding: 1.5rem; line-height: 1.5 }}
.table {{ overflow: auto }} table {{ border-collapse: collapse; width: 100% }}
th, td {{ text-align: left; padding: .65rem; border-bottom: 1px solid GrayText }}
code {{ word-break: break-all }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: .8rem; margin-top: .8rem }}
.card {{ border: 1px solid GrayText; border-radius: 8px; padding: .85rem; display: flex; flex-direction: column; gap: .6rem }}
.row-top {{ display: flex; justify-content: space-between; align-items: center; gap: .5rem }}
.badge {{ font-size: .8rem; padding: .1rem .5rem; border-radius: 999px; border: 1px solid GrayText }}
.badge.ok {{ border-color: #2ea043 }}
.flow {{ display: flex; flex-direction: column; gap: .4rem; font-size: .85rem }}
form {{ display: flex; gap: .4rem; flex-wrap: wrap }}
input {{ flex: 1 1 120px; min-width: 0; padding: .35rem .5rem }}
button {{ padding: .35rem .65rem; cursor: pointer }}
</style>
<main><h1>{heading}</h1>{content}{ms_block}{auth_block}</main>
{script_tag}</html>
"""
