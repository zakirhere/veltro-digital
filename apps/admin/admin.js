// Veltro quote workspace. Talks to /api/admin/* (server/app/admin.py).
// Kept out of index.html because the site's Content-Security-Policy blocks inline scripts.
'use strict'
const $ = id => document.getElementById(id)

const preferenceKey = 'veltro.admin.appearance'
function applyPreference (value) {
  const mode = ['light', 'dark'].includes(value) ? value : 'system'
  document.querySelectorAll('[data-mode]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.mode === mode)))
  $('night').media = mode === 'system' ? '(prefers-color-scheme: dark)'
    : mode === 'dark' ? 'all' : 'not all'
  document.documentElement.style.colorScheme = mode === 'system' ? 'light dark' : mode
}
{
  try { applyPreference(localStorage.getItem(preferenceKey)) } catch { applyPreference('system') }
  window.addEventListener('storage', e => {
    if (e.key === preferenceKey || e.key === null) applyPreference(e.newValue)
  })
}

const account = $('account')
document.querySelectorAll('[data-mode]').forEach(button => {
  button.onclick = () => {
    applyPreference(button.dataset.mode)
    try { localStorage.setItem(preferenceKey, button.dataset.mode) } catch { /* Session only */ }
  }
})
document.addEventListener('click', event => {
  if (!account.contains(event.target)) account.open = false
})
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && account.open) {
    account.open = false
    account.querySelector('summary').focus()
  }
})
const fields = {width: 'Width (m)', depth: 'Depth (m)', height: 'Height (m)', floors: 'Floors', shafts: 'Identical shafts',
  months: 'Months', extra: 'One-time fees ₹', tax: 'Tax %'}
const sample = [['Base jack', 4, 3.5, 20], ['Vertical 3 m', 136, 14.2, 45], ['Ledger 1.2 m', 400, 4.4, null],
  ['Steel plank', 4, 18.5, 90], ['Safety net', 30, 1, null], ['Full-height barricade', 30, 30, 400]]
const blank = {project: '', width: 1.5, depth: 1.5, height: 100, floors: 30, shafts: 1, months: 1, extra: 0, tax: 0, notes: '', rows: []}
let saved = [], catalogue = [], dirty = false
const fmt = n => Number(n).toLocaleString('en-IN', {maximumFractionDigits: 2})

// ---------- Unsaved changes guard ----------
window.addEventListener('beforeunload', e => { if (dirty) { e.preventDefault(); e.returnValue = '' } })
const leaveOk = () => !dirty || confirm('You have unsaved changes in this quote. Leave without saving?')

// ---------- Editor ----------
for (const [id, label] of Object.entries(fields)) {
  const whole = ['floors', 'months', 'shafts'].includes(id)
  const l = document.createElement('label'), input = document.createElement('input')
  l.textContent = label
  Object.assign(input, {required: true, type: 'number', id, step: whole ? 1 : 'any'})
  input.min = whole ? 1 : ['extra', 'tax'].includes(id) ? 0 : 0.01
  l.append(input)
  $('fields').append(l)
}

function row (r = {}) {
  const tr = $('rows').insertRow()
  for (const key of ['name', 'qty', 'kg', 'rate']) {
    const input = document.createElement('input')
    if (key !== 'name') { input.type = 'number'; input.min = 0; input.step = key === 'qty' ? 1 : 'any' }
    input.required = key !== 'rate'
    input.value = r[key] ?? ''
    input.placeholder = key === 'rate' ? 'TBD' : ''
    input.setAttribute('aria-label', key)
    tr.insertCell().append(input)
  }
  for (let i = 0; i < 3; i++) tr.insertCell()
  const remove = document.createElement('button')
  Object.assign(remove, {type: 'button', className: 'alt', textContent: '×', title: 'Remove material'})
  remove.onclick = () => { tr.remove(); dirty = true; update() }
  tr.insertCell().append(remove)
}

function read () {
  const q = {customer: $('customer').value.trim(), site: $('site').value.trim(), validDays: +$('validDays').value,
    terms: $('terms').value.trim(), confirmed: $('confirmed').checked, project: $('project').value.trim(), notes: $('notes').value, rows: []}
  for (const id in fields) q[id] = +$(id).value
  for (const tr of $('rows').rows) {
    const [name, qty, kg, rate] = Array.from(tr.querySelectorAll('input'), i => i.value)
    q.rows.push({name, qty: +qty, kg: +kg, rate: rate === '' ? null : +rate})
  }
  return q
}

// Same rules as the server (server/app/admin.py totals); the server's numbers are used for saved quotes.
function totals (q, draw = false) {
  let pcs = 0, weight = 0, monthly = 0, missing = 0
  q.rows.forEach((r, i) => {
    const n = r.qty * q.shafts, w = n * r.kg, c = r.rate === null ? 0 : n * r.rate
    pcs += n; weight += w; monthly += c
    if (n && r.rate === null) missing++
    if (draw) [fmt(n), fmt(w), r.rate === null ? 'TBD' : fmt(c)].forEach((v, j) => { $('rows').rows[i].cells[j + 4].textContent = v })
  })
  return {pcs, weight, monthly, missing, total: (monthly * q.months + q.extra) * (1 + q.tax / 100)}
}

let pdfUrl, pdfId, pdfVersion = 0
function resetPdf (id) {
  pdfVersion++
  pdfId = id
  if (pdfUrl) URL.revokeObjectURL(pdfUrl)
  pdfUrl = null
  $('pdfLinks').hidden = true
  $('makePdf').hidden = false
  $('makePdf').disabled = !id
  $('pdfStatus').textContent = id ? 'Uses saved quote #' + id + '. Internal notes stay private.' : 'Save a quote to prepare its PDF.'
}
$('makePdf').onclick = async () => {
  const version = pdfVersion
  $('makePdf').disabled = true
  $('pdfStatus').textContent = 'Preparing quotation…'
  try {
    const response = await fetch('/api/admin/quotes/' + pdfId + '/pdf', {headers: {'X-Veltro':'1'}})
    if (!response.ok) {
      const problem = await response.json().catch(() => null)
      const fallback = response.status === 401 ? 'Sign in again to prepare the PDF.'
        : 'Could not prepare PDF (HTTP ' + response.status + '). Your quote is saved. Try again.'
      throw Error(typeof problem?.detail === 'string' ? problem.detail : fallback)
    }
    if (!response.headers.get('content-type')?.startsWith('application/pdf')) throw Error('PDF unavailable.')
    const blob = await response.blob()
    if (version !== pdfVersion) return
    const file = response.headers.get('content-disposition')?.match(/filename="([^"]+)"/)?.[1] || 'Veltro.pdf'
    pdfUrl = URL.createObjectURL(blob)
    $('viewPdf').href = $('downloadPdf').href = pdfUrl
    $('downloadPdf').download = file
    $('pdfStatus').textContent = file.includes('DRAFT') ? 'Draft only. Check customer details, rates and approval.' : 'Customer quotation ready for review.'
    $('pdfLinks').hidden = false
    $('makePdf').hidden = true
  } catch (e) {
    if (version === pdfVersion) $('pdfStatus').textContent = e.message
  } finally {
    if (version === pdfVersion) $('makePdf').disabled = false
  }
}
function update (preserveApproval = false) {
  if (!preserveApproval) $('confirmed').checked = false
  resetPdf(null)
  const {pcs, weight, monthly, missing, total} = totals(read(), true)
  $('stats').replaceChildren(...[['Pieces', pcs], ['Weight (kg)', weight], ['Monthly rent', monthly],
    [missing ? 'Partial total' : 'Project total', total]].map(([k, v]) => {
    const d = document.createElement('div'), s = document.createElement('span'), b = document.createElement('b')
    s.textContent = k; b.textContent = (k.includes("rent") || k.includes("total") ? "₹" : "") + fmt(v); d.append(s, b); return d
  }))
  $('warning').textContent = missing ? missing + ' missing rate(s) excluded. Confirm tax and fees.' : ''
}

function clearRoiHash () {
  history.replaceState(history.state, '', location.pathname + location.search)
}
function show (section) {
  if (section !== 'roi' && location.hash === '#roi') clearRoiHash()
  for (const [key, view] of Object.entries({new: 'editor', past: 'library', cat: 'catalogue'})) {
    if (section === view) $(key).setAttribute('aria-current', 'page')
    else $(key).removeAttribute('aria-current')
  }
  for (const id of ['editor', 'library', 'catalogue', 'roi']) $(id).hidden = id !== section
}

const defaultTerms = [
  'Hire starts on dispatch. Agree return dates and extensions in writing.',
  'Agree advance payment and refundable security before dispatch.',
  'Transport, loading and unloading are separate unless included in the stated fees.',
  'The hirer is responsible for site custody. Loss or damage is assessed at replacement cost.'
].join('\n')
function openQuote (q, id, deleted = false) {
  $('customer').value = q.customer || ''
  $('site').value = q.site || ''
  $('validDays').value = q.validDays ?? 15
  $('terms').value = q.terms ?? defaultTerms
  $('msg').textContent = ''
  show('editor')
  $('title').textContent = id ? 'Review #' + id : 'New rental quote'
  $('save').textContent = id ? 'Save as new quote' : 'Save new quote'
  for (const key in q) if (key !== 'rows' && $(key) && Object.hasOwn(blank, key)) $(key).value = q[key]
  $('rows').replaceChildren(); q.rows.forEach(row); update()
  $('confirmed').checked = !!q.confirmed
  resetPdf(deleted ? null : id)
  dirty = false
}

$('example').onclick = () => {
  if (($('rows').rows.length || $('project').value || $('notes').value) && !confirm('Replace current draft with example?')) return
  openQuote({...blank, project: 'Sample · 100 m elevator shaft', tax: 18,
    notes: 'Lotus historical rates and estimated barricade rate. Verify sizes, supports, bracing, connectors and all omitted items. Illustrative 18% GST.',
    rows: sample.map(([name, qty, kg, rate]) => ({name, qty, kg, rate}))})
}
$('add').onclick = () => { row(); dirty = true; update() }
$('editor').oninput = e => { $('msg').textContent = ''; dirty = true; update(e.target === $('confirmed')) }

// New rows from the catalogue start at quantity 0 and copy the current weight and rate.
$('pick').onchange = () => {
  const item = catalogue.find(i => String(i.id) === $('pick').value)
  $('pick').value = ''
  if (!item) return
  row({name: item.name, qty: 0, kg: item.kg ?? '', rate: item.rate ?? ''})
  dirty = true; update()
}

function fillPicker () {
  const sel = $('pick')
  sel.length = 1
  for (const i of catalogue) {
    const o = document.createElement('option')
    o.value = i.id
    o.textContent = i.name + ' · ' + (i.kg ?? '?') + ' kg · ' + (i.rate === null ? 'rate TBD' : '₹' + fmt(i.rate) + '/mo')
    sel.append(o)
  }
}

// ---------- Server ----------
async function api (path, data) {
  const r = await fetch('/api/admin/' + path, {
    method: data === undefined ? 'GET' : 'POST', credentials: 'same-origin',
    headers: {'X-Veltro': '1', 'Content-Type': 'application/json'},
    body: data === undefined ? undefined : JSON.stringify(data)})
  let value = null
  try { value = await r.json() } catch {}
  if (!r.ok) {
    if (r.status === 422) throw Error('Check quantities, dimensions and amounts.')
    throw Error(typeof value?.detail === 'string' ? value.detail : 'Request failed (' + r.status + ')')
  }
  return value
}
const run = f => async e => { e?.preventDefault(); try { await f() } catch (err) { $('msg').textContent = err.message; window.scrollTo(0, 0) } }

async function loadCatalogue () { catalogue = await api('catalogue'); fillPicker() }

async function enter (name) {
  $('workspace').hidden = false
  $('avatar').textContent = name.slice(0, 1).toUpperCase()
  $('user').textContent = name
  $('login').hidden = true; $('app').hidden = $('out').hidden = false
  if (location.hash === '#roi') show('roi')
  else openQuote(blank)
  await loadCatalogue()
}

$('login').onsubmit = run(async () => { await enter(await api('login', {name: $('who').value, password: $('pw').value})); $('pw').value = '' })
$('out').onclick = run(async () => { if (!leaveOk()) return; await api('logout', {}); dirty = false; location.reload() })
$('new').onclick = () => { if (leaveOk()) openQuote(blank) }
$('editor').onsubmit = run(async () => {
  const q = read()
  if (q.confirmed && (!q.customer || !q.site || !q.terms || !q.rows.some(r => r.qty) || q.rows.some(r => r.qty && r.rate === null))) {
    throw Error('Complete the customer, site, terms and rates, or uncheck confirmation to save a draft.')
  }
  if (!q.rows.length) throw Error('Add at least one material.')
  $('save').disabled = true
  try {
    const id = await api('quotes', q)
    openQuote(q, id)
    $('msg').textContent = 'Saved quote #' + id + ' to shared history.'
    window.scrollTo(0, 0)
  } finally { $('save').disabled = false }
})

// ---------- Saved quotes ----------
let inTrash = false
async function loadHistory (deleted) {
  saved = await api(deleted ? 'quotes?deleted=true' : 'quotes')
  inTrash = deleted
  $('historyTitle').textContent = deleted ? 'Deleted quotes' : 'Saved quotes'
  $('trash').textContent = deleted ? 'Back to saved quotes' : 'Deleted quotes'
  $('search').value = ''
  $('msg').textContent = ''
  dirty = false
  show('library')
  historyList()
}
$('trash').onclick = run(() => loadHistory(!inTrash))
function historyList () {
  $('history').replaceChildren()
  const term = $('search').value.toLowerCase()
  for (const r of saved) {
    const t = r.totals || totals(r.data), b = document.createElement('button')
    b.textContent = '#' + r.id + ' · ' + r.data.project + ' · ' + r.author + ' · ' + r.created + ' UTC · ' +
      fmt(t.weight) + ' kg · ₹' + fmt(t.total) + (t.missing ? ' (partial)' : '')
    if (!b.textContent.toLowerCase().includes(term)) continue
    const cell = (cls, text) => {
      const el = document.createElement('span')
      el.className = cls
      el.textContent = text
      return el
    }
    const project = cell('project', r.data.project)
    const date = new Date(r.created.replace(' ', 'T') + 'Z')
    const stamp = isNaN(date) ? r.created + ' UTC' : date.toLocaleString('en-IN', {
      dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata'
    }) + ' IST'
    project.append(cell('meta', r.author + ' · ' + stamp))
    const weight = cell('weight', fmt(t.weight) + ' kg')
    weight.append(cell('meta', fmt(t.pcs) + ' pieces'))
    const amount = cell('amount', '₹' + fmt(t.total))
    amount.append(cell(t.missing ? 'partial' : 'complete', t.missing ? 'Partial total' : 'Total'))
    b.replaceChildren(cell('ref', '#' + r.id), project, weight, amount)
    b.className = 'alt'
    b.onclick = () => openQuote(r.data, r.id, inTrash)
    const line = document.createElement('div')
    const action = document.createElement('button')
    const restoring = inTrash
    action.type = 'button'
    action.textContent = restoring ? 'Restore' : 'Delete'
    action.setAttribute('aria-label', action.textContent + ' quote #' + r.id)
    action.title = action.getAttribute('aria-label')
    action.className = restoring ? 'action' : 'action delete'
    action.innerHTML = restoring
      ? '<svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 4v6h6M3 10a9 9 0 1 1 2 9M12 7v5l3 2"/></svg>'
      : '<svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7"/></svg>'
    action.onclick = run(async () => {
      if (!restoring && !confirm('Delete quote #' + r.id + ' · ' + r.data.project +
        ' for everyone? You can restore it from Deleted quotes.')) return
      action.disabled = true
      try {
        await api('quotes/' + r.id + (restoring ? '/restore' : '/delete'), {})
        if (!line.isConnected) return
        saved = saved.filter(item => item.id !== r.id)
        historyList()
        $('msg').textContent = 'Quote #' + r.id + (restoring ? ' restored.' : ' moved to Deleted quotes.')
      } finally { action.disabled = false }
    })
    line.append(b, action)
    $('history').append(line)
  }
  if (!$('history').children.length) $('history').textContent = 'No matching quotes.'
}
$('search').oninput = historyList
$('past').onclick = run(async () => {
  if (!leaveOk()) return
  await loadHistory(false)
})

// ---------- Catalogue screen ----------
function itemRow (item = {id: null, name: '', unit: 'Pc', kg: null, rate: null, note: ''}) {
  const tr = $('items').insertRow()
  const inputs = {}
  for (const [key, type] of [['name', 'text'], ['unit', 'text'], ['kg', 'number'], ['rate', 'number'], ['note', 'text']]) {
    const input = document.createElement('input')
    input.type = type
    if (type === 'number') { input.min = 0; input.step = 'any'; input.placeholder = 'TBD' }
    input.value = item[key] ?? ''
    input.setAttribute('aria-label', key)
    inputs[key] = input
    tr.insertCell().append(input)
  }
  tr.insertCell().textContent = item.updated ? item.updated.slice(0, 10) + ' · ' + item.updated_by : 'new'
  const save = document.createElement('button')
  Object.assign(save, {type: 'button', className: 'alt', textContent: 'Save'})
  save.onclick = run(async () => {
    const num = v => v.value === '' ? null : +v.value
    const body = {id: item.id, name: inputs.name.value.trim(), unit: inputs.unit.value.trim() || 'Pc',
      kg: num(inputs.kg), rate: num(inputs.rate), note: inputs.note.value.trim()}
    if (!body.name) throw Error('Enter a material name.')
    await api('catalogue', body)
    await loadCatalogue(); drawCatalogue()
    $('msg').textContent = 'Catalogue saved: ' + body.name
  })
  tr.insertCell().append(save)
}
function drawCatalogue () { $('items').replaceChildren(); catalogue.forEach(itemRow) }
$('cat').onclick = run(async () => {
  if (!leaveOk()) return
  dirty = false
  await loadCatalogue(); drawCatalogue()
  $('msg').textContent = ''; show('catalogue')
})
$('additem').onclick = () => itemRow()

api('me').then(enter).catch(() => {})

for (const table of document.querySelectorAll('table')) {
  const labels = Array.from(table.tHead.rows[0].cells, th => th.textContent)
  const observer = new MutationObserver(changes => {
    for (const change of changes) for (const tr of change.addedNodes) {
      if (tr.cells) Array.from(tr.cells).forEach((td, i) => { td.dataset.label = labels[i] })
    }
  })
  observer.observe(table.tBodies[0], {childList: true})
}

window.addEventListener('hashchange', () => {
  if ($('app').hidden) return
  if (location.hash !== '#roi') {
    if (!$('roi').hidden) openQuote(blank)
    return
  }
  if (!leaveOk()) {
    clearRoiHash()
    return
  }
  dirty = false
  $('msg').textContent = ''
  show('roi')
})
