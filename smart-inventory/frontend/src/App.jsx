import { useEffect, useRef, useState } from 'react'
import Chart from 'chart.js/auto'

const navItems = [
  ['Overview', 'Overview', '◉'], ['Products', 'Products', '▣'], ['Scan batch', 'Scan batch', '▤'],
  ['Add product', 'Add product', '+'], ['Stock alerts', 'Stock alerts', '⚠'],
  ['Expiry alerts', 'Expiry alerts', '◷'], ['Activity', 'Stock activity', '⇄'],
  ['Adjustments', 'Stock adjustments', '±'], ['Forecast', 'Demand forecast', '↗'],
  ['Charts', 'Charts', '▦'], ['Reports', 'Reports', '☰'], ['Users', 'Manage Users', '♙'],
]
const descriptions = {
  Overview: 'A clearer picture of your stock. A smoother day ahead.',
  Products: 'Search your inventory and record stock in or out.',
  Batches: 'View active batches and download QR labels.',
  'Stock alerts': 'Review low and out-of-stock products.',
  'Expiry alerts': 'Keep upcoming expiry dates in sight.',
  Adjustments: 'Remove damaged or lost units from stock.',
  Activity: 'Browse recorded movements by date range.',
  Forecast: 'Estimate outgoing stock for the next seven days.',
  Charts: 'Explore your inventory and recorded stock movements.',
  Reports: 'Review your stock and export the report you need.',
  'Scan batch': 'Use your camera, upload a QR image, or enter a batch code.',
  Users: 'Manage accounts and permissions.',
}
const pageTitles = { Activity: 'Stock activity', Adjustments: 'Stock adjustments', Forecast: 'Demand forecast', Users: 'Manage Users' }
const pageNames = new Set(['Overview', 'Products', 'Batches', 'Stock alerts', 'Expiry alerts', 'Adjustments', 'Activity', 'Forecast', 'Charts', 'Reports', 'Scan batch', 'Users'])
function readPageLocation() {
  const params = new URLSearchParams(window.location.search)
  const tab = pageNames.has(params.get('view')) ? params.get('view') : 'Overview'
  const product = params.get('product')
  const form = params.get('form')
  let edit = null
  if (tab === 'Products' && form === 'add') edit = { kind: 'product' }
  if (tab === 'Products' && form === 'edit' && product && /^\d+$/.test(product)) edit = { kind: 'product', id: Number(product) }
  if (tab === 'Products' && (form === 'in' || form === 'out') && product && /^\d+$/.test(product)) {
    edit = { kind: 'stock', id: Number(product), action: form === 'in' ? 'IN' : 'OUT' }
  }
  return { tab, edit, selected: tab === 'Batches' ? product || '' : '' }
}
function pageUrl(tab, edit, selected) {
  const params = new URLSearchParams()
  if (tab !== 'Overview') params.set('view', tab)
  if (tab === 'Batches' && selected) params.set('product', selected)
  if (tab === 'Products' && edit) {
    params.set('form', edit.kind === 'stock' ? edit.action.toLowerCase() : edit.id ? 'edit' : 'add')
    if (edit.id) params.set('product', String(edit.id))
  }
  const query = params.toString()
  return `${window.location.pathname}${query ? `?${query}` : ''}`
}
const money = (n) => Number(n || 0).toFixed(2)
async function json(response) {
  const data = await response.json()
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`)
  return data
}
function Table({ heads, rows }) {
  return <div className="table-wrap"><table><thead><tr>{heads.map((h) => <th key={h}>{h}</th>)}</tr></thead>
    <tbody>{rows.length ? rows.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j}>{cell}</td>)}</tr>) :
      <tr><td colSpan={heads.length}>No records found.</td></tr>}</tbody></table></div>
}
function Input({ label, name, type = 'text', value = '', children, required, min, step }) {
  return <label>{label}{children ? <select name={name} defaultValue={value}>{children}</select> :
    <input name={name} type={type} defaultValue={value ?? ''} required={required} min={min} step={step} />}</label>
}
const movementRows = (rows) => rows.map((m) => [m.timestamp, m.product_name, m.username, m.movement_type, m.action, m.quantity, m.reason, m.notes, m.batch_details])
function Movements({ rows }) { return <Table heads={['Date', 'Product', 'User', 'Type', 'Action', 'Units', 'Reason', 'Notes', 'Batches']} rows={movementRows(rows)} /> }

export default function App() {
  const [session, setSession] = useState(null)
  const [data, setData] = useState(null)
  const [tab, setTab] = useState(() => readPageLocation().tab)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const [mode, setMode] = useState('login')
  const [edit, setEdit] = useState(() => readPageLocation().edit)
  const [selected, setSelected] = useState(() => readPageLocation().selected)
  const [activity, setActivity] = useState({ rows: [], page: 1, page_count: 1, total: 0 })
  const [filters, setFilters] = useState({ start: '', end: '', type: '', page: 1 })
  const [report, setReport] = useState('stock')
  const [scanResult, setScanResult] = useState(null)
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [adjustmentRevision, setAdjustmentRevision] = useState(0)

  useEffect(() => { fetch('/api/session').then(json).then(setSession).catch(() => setError('Start Flask on port 5000.')) }, [])
  useEffect(() => { if (session?.user) refresh() }, [session?.user?.id])
  useEffect(() => {
    if (!message) return undefined
    const timer = window.setTimeout(() => setMessage(''), 2000)
    return () => window.clearTimeout(timer)
  }, [message])
  useEffect(() => {
    if (!error) return undefined
    const timer = window.setTimeout(() => setError(''), 2000)
    return () => window.clearTimeout(timer)
  }, [error])
  useEffect(() => {
    if (!session?.user || !['Activity', 'Adjustments'].includes(tab)) return
    const params = new URLSearchParams(filters)
    if (tab === 'Adjustments') params.set('type', 'adjustment')
    fetch(`/api/movements?${params}`).then(json).then(setActivity).catch((e) => setError(e.message))
  }, [session?.user?.id, tab, filters])
  useEffect(() => {
    const restorePage = () => {
      const location = readPageLocation()
      setTab(location.tab)
      setEdit(location.edit)
      setSelected(location.selected)
      setError('')
    }
    window.addEventListener('popstate', restorePage)
    return () => window.removeEventListener('popstate', restorePage)
  }, [])

  function goTo(nextTab, nextEdit = null, nextSelected = '', replace = false) {
    const url = pageUrl(nextTab, nextEdit, nextSelected)
    const current = `${window.location.pathname}${window.location.search}`
    if (url !== current) window.history[replace ? 'replaceState' : 'pushState'](null, '', url)
    setTab(nextTab)
    setEdit(nextEdit)
    setSelected(nextSelected)
    setError('')
  }

  async function refresh() { try { setData(await json(await fetch('/api/workspace'))) } catch (e) { setError(e.message) } }
  async function post(path, fields = {}, done) {
    setBusy(true); setError(''); setMessage('')
    const body = fields instanceof FormData ? fields : new FormData()
    if (!(fields instanceof FormData)) Object.entries(fields).forEach(([k, v]) => body.set(k, v))
    body.set('csrf_token', session.csrf_token)
    try {
      const result = await json(await fetch(path, { method: 'POST', body }))
      if (result.csrf_token) setSession(result)
      if (result.message) setMessage(result.message)
      if (done) await done(result)
      return result
    } catch (e) { setError(e.message); return null }
    finally { setBusy(false) }
  }
  async function submit(event, path) {
    event.preventDefault()
    const result = await post(path, new FormData(event.currentTarget))
    if (result) {
      if (tab === 'Products') goTo('Products', null, '', true)
      if (path === '/api/adjustments') setAdjustmentRevision((old) => old + 1)
      await refresh()
      setFilters((old) => ({ ...old }))
    }
  }
  const products = data?.products || []
  const batches = data?.batches || []
  const product = products.find((p) => p.id === edit?.id)
  const admin = session?.user?.role === 'admin'

  const navigate = (next) => next === 'Add product'
    ? goTo('Products', { kind: 'product' }) : goTo(next)
  const stockAlerts = products.filter((p) => p.stock_status !== 'In Stock').length
  const expiryAlerts = data?.expiry_alerts?.length || 0
  const headingTitle = tab === 'Products' && edit?.kind === 'product' ? edit.id ? 'Edit product' : 'Add product'
    : tab === 'Products' && edit?.kind === 'stock' ? edit.action === 'OUT' ? 'Stock Out' : 'Stock In'
      : pageTitles[tab] || tab

  return <div className={session?.user ? 'dashboard-page' : 'auth-page'}>
    {!session?.user ? <main className="container auth-shell">
      <aside className="auth-visual"><div className="sidebar-brand"><span className="brand-mark">▣</span><span>Smart Inventory<small>Your inventory, simplified</small></span></div>
        <div><p className="eyebrow">LESS GUESSWORK. MORE CLARITY.</p><h2>Good stock.<br />Great possibilities.</h2><p>Your products, people, and stock movements.<br />One organized place to keep it all moving.</p></div>
        <img src="/warehouse.svg" alt="An organized warehouse" /><p className="auth-caption">A smarter space for your everyday inventory.</p>
      </aside><div className="auth-content">
      {error && <div className="flash flash-error" role="alert">{error}</div>}{message && <div className="flash flash-success">{message}</div>}
      {!session && !error && <p>Connecting…</p>}
      {session && <section className="card login-card"><p className="eyebrow">{mode === 'login' ? 'YOUR WORKSPACE AWAITS' : "LET'S GET ORGANIZED"}</p>
        <h1>{mode === 'login' ? 'Welcome back' : 'Create your account'}</h1><p className="muted">{mode === 'login' ? 'Admin and User accounts share the same inventory.' : 'Create a User account to access the inventory.'}</p>
        <form className="stack" onSubmit={async (e) => { e.preventDefault(); const r = await post(mode === 'login' ? '/api/login' : '/api/signup', new FormData(e.currentTarget)); if (r && mode === 'signup') setMode('login') }}>
          <Input label="Username" name="username" required /><Input label="Password" name="password" type="password" required />
          {mode === 'signup' && <><p className="muted small">Use at least 8 characters.</p><Input label="Confirm password" name="confirm_password" type="password" required /></>}
          <button className="btn btn-primary" disabled={busy}>{mode === 'login' ? 'Log in' : 'Sign Up'}</button>
        </form><p className="small">{mode === 'login' ? "Don't have an account? " : 'Already have an account? '}
          <button type="button" className="link-button" onClick={() => setMode(mode === 'login' ? 'signup' : 'login')}>{mode === 'login' ? 'Sign Up' : 'Log In'}</button></p>
      </section>}
      </div></main> : <>
      <aside className="sidebar"><div className="sidebar-brand"><span className="brand-mark">▣</span><span>Smart Inventory<small>Your inventory, simplified</small></span></div>
        <p className="nav-label">WORKSPACE</p><nav aria-label="Main navigation">
          {navItems.filter(([key]) => (key !== 'Users' && key !== 'Add product') || admin).map(([key, label, symbol]) =>
            <div key={key}>{key === 'Users' && <p className="nav-label">ADMINISTRATION</p>}
              <button className={`nav-link ${tab === key || key === 'Add product' && tab === 'Products' && edit?.kind === 'product' ? 'active' : ''}`} onClick={() => navigate(key)}>
                <span className="nav-icon" aria-hidden="true">{symbol}{(key === 'Stock alerts' ? stockAlerts : key === 'Expiry alerts' ? expiryAlerts : 0) > 0 && <span className="nav-alert-badge">!</span>}</span>{label}</button></div>)}</nav>
        <div className="sidebar-note"><span className="note-icon">✦</span><strong>A little more organized.</strong><p>Keep your stock in sight and your day on track.</p></div>
        <div className="sidebar-profile"><span className="avatar">{session.user.username[0]?.toUpperCase()}</span><div><strong>{session.user.username}</strong><small>{session.user.role} workspace</small></div></div>
      </aside>
      <header className="topbar"><span className="breadcrumb">Workspace <span>/</span> <strong>{headingTitle}</strong></span>
        <div className="who"><span>{session.user.username}</span><span className={`badge role-${session.user.role}`}>{session.user.role}</span>
          {admin && <button className="btn btn-ghost" onClick={() => navigate('Users')}>Manage Users</button>}
          <button className="btn btn-ghost" onClick={() => post('/api/logout', {}, () => { setData(null); goTo('Overview', null, '', true) })}>Log out</button></div></header>
      <main className="container">
      {error && <div className="flash flash-error" role="alert">{error}</div>}{message && <div className="flash flash-success">{message}</div>}
      <div className="page-heading"><div><p className="eyebrow">SMART INVENTORY WORKSPACE</p><h1>{headingTitle}</h1><p className="muted">{descriptions[tab]}</p></div>
        {admin && tab === 'Products' && !edit && <button className="btn btn-primary" onClick={() => navigate('Add product')}>+ Add product</button>}</div>
      {!data && <p>Loading inventory…</p>}{data && <>
      {tab === 'Overview' && <>
        <section className="welcome-banner"><div><span className="welcome-tag">LET’S KEEP THINGS MOVING</span><h2>Hello, {session.user.username}!</h2>
          <p>Everything you need for a well-stocked day,<br />all in one place.</p>
          <button className="banner-link" onClick={() => navigate('Products')}>Explore your inventory <span>→</span></button></div>
          <img src="/warehouse.svg" alt="A person organizing warehouse shelves" /></section>
        <section className="stats">{[
          ['▣', 'Total products', data.stats.total_products, ''],
          ['⇄', 'Total units', data.stats.total_units, ''],
          ['⚠', 'Low stock', data.stats.low_stock, 'warn'],
          ['⊖', 'Out of stock', data.stats.out_of_stock, 'danger'],
          ['₹', 'Total stock value', `₹${money(data.stats.total_value)}`, ''],
        ].map(([symbol, label, value, state]) => <div className={`stat ${state}`} key={label}><span className="stat-symbol">{symbol}</span><span className="stat-label">{label}</span><span className="stat-value">{value}</span></div>)}</section>
        <section className="overview-links">{[
          ['INVENTORY', 'Manage your products →', 'Search products and record stock movements.', 'Products'],
          ['EXPIRY TRACKING', `${expiryAlerts} batches need attention →`, 'View expired stock and items expiring within 30 days.', 'Expiry alerts'],
          ['ANALYTICS', 'Explore your charts →', 'Stock health, category totals, value and monthly movements.', 'Charts'],
          ['REPORTS', 'Review and export reports →', 'Current stock, low stock and movement reports.', 'Reports'],
        ].map(([eyebrow, title, description, target]) => <button className="card overview-link" key={title} onClick={() => navigate(target)}>
          <span>{eyebrow}</span><h2>{title}</h2><p>{description}</p></button>)}</section>
      </>}
      {tab === 'Products' && <section className="card">{!edit && <><div className="card-head"><h2>Products</h2><div className="filters">
          <input type="search" placeholder="Search by name…" aria-label="Search products" value={search} onChange={(e) => setSearch(e.target.value)} />
          <select aria-label="Filter by status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}><option value="all">All</option><option>In Stock</option><option>Low Stock</option><option>Out of Stock</option></select>
        </div></div>
        <Table heads={['Name', 'Category', 'Price', 'Qty', 'Min', 'Inventory value', 'Status', 'Batches / expiry dates', 'Stock In / Out', ...(admin ? ['Admin'] : [])]}
          rows={products.filter((p) => p.name.toLowerCase().includes(search.toLowerCase()) && (statusFilter === 'all' || p.stock_status === statusFilter)).map((p) => [
          p.name, p.category, `₹${money(p.price)}`, p.quantity, p.min_stock, `₹${money(p.value)}`,
          <span className={`status ${p.stock_status.toLowerCase().replaceAll(' ', '-')}`}>{p.stock_status}</span>,
          <div className="batch-cell">{batches.filter((b) => b.product_id === p.id).map((b) => <div className="batch-line" key={b.id}>
            <button className="text-link" onClick={() => goTo('Batches', null, String(p.id))}>Batch #{b.id}</button> · {b.quantity} units<br /><code>SI-BATCH-{b.id}</code><br />{b.expiry_date || 'No expiry'}
            {b.expiry_date && <><br /><span className={`status ${b.expiry_status === 'Expired' ? 'out-of-stock' : b.days_until_expiry <= 30 ? 'low-stock' : 'in-stock'}`}>{b.expiry_status}</span></>}</div>)}
            {!batches.some((b) => b.product_id === p.id) && <span className="muted">No stock</span>}
            <button className="text-link" onClick={() => goTo('Batches', null, String(p.id))}>Active batch QR labels</button></div>,
          <div className="row-actions"><button className="btn btn-small btn-in" onClick={() => goTo('Products', { kind: 'stock', id: p.id, action: 'IN' })}>Stock in</button>
            <button className="btn btn-small btn-out" onClick={() => goTo('Products', { kind: 'stock', id: p.id, action: 'OUT' })}>Stock out</button></div>,
          ...(admin ? [<div className="row-actions"><button className="btn btn-small btn-ghost" onClick={() => goTo('Products', { kind: 'product', id: p.id })}>Edit</button>
            <button className="btn btn-small btn-danger" onClick={() => { if (window.confirm(`Delete ${p.name}?`)) post(`/api/products/${p.id}/delete`, {}, refresh) }}>Delete</button></div>] : []),
        ])} /></>}
        {edit?.kind === 'product' && <form className="form-panel" key={edit.id || 'new'} onSubmit={(e) => submit(e, edit.id ? `/api/products/${edit.id}` : '/api/products')}><h3>{product ? `Edit ${product.name}` : 'Add product'}</h3>
          <Input label="Name" name="name" value={product?.name} required /><Input label="Category" name="category" value={product?.category || 'Uncategorized'} />
          <Input label="Quantity" name="quantity" type="number" min="0" step="1" value={product?.quantity || 0} required />
          <Input label="Minimum stock" name="min_stock" type="number" min="0" step="1" value={product?.min_stock || 0} required />
          <Input label="Price" name="price" type="number" min="0" step="0.01" value={product?.price || 0} required />
          <Input label="Expiry date" name="expiry_date" type="date" value={product?.expiry_date} />
          <div className="row-actions"><button disabled={busy}>Save</button><button type="button" className="secondary" onClick={() => goTo('Products', null, '', true)}>Cancel</button></div></form>}
        {edit?.kind === 'stock' && product && <StockForm product={product} batches={batches.filter((b) => b.product_id === product.id)} action={edit.action} busy={busy}
          onSubmit={(e) => submit(e, `/api/products/${product.id}/stock`)} onCancel={() => goTo('Products', null, '', true)} />}
      </section>}
      {tab === 'Products' && edit?.kind === 'stock' && product && <section className="card"><h2>Current batches</h2>
        <Table heads={['Batch', 'Quantity', 'Expiry date', 'Status']} rows={batches.filter((b) => b.product_id === product.id).map((b) => [`#${b.id}`, b.quantity, b.expiry_date || 'No expiry', b.expiry_status])} />
      </section>}
      {tab === 'Batches' && <section className="card"><h2>Active batches</h2><label>Product<select value={selected} onChange={(e) => goTo('Batches', null, e.target.value, true)}><option value="">All</option>{products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>
        <Table heads={['Batch', 'Batch code', 'Product', 'Quantity', 'Expiry', 'Status', 'QR label']} rows={batches.filter((b) => !selected || b.product_id === Number(selected)).map((b) => [
          `#${b.id}`, <code>SI-BATCH-{b.id}</code>, b.name, b.quantity, b.expiry_date || 'No expiry', b.expiry_status,
          <div className="qr-label-cell"><img className="qr-small" src={`/batches/${b.id}/qr.png`} alt={`QR for batch ${b.id}`} /><a href={`/batches/${b.id}/qr.png?download=1`}>Download</a></div>])} /></section>}
      {tab === 'Stock alerts' && <section className="card alerts-card"><h2>Stock alerts</h2><Table heads={['Product', 'Quantity', 'Minimum', 'Status', 'Suggested restock']} rows={products.filter((p) => p.stock_status !== 'In Stock').map((p) => [p.name, p.quantity, p.min_stock, <span className={`status ${p.stock_status.toLowerCase().replaceAll(' ', '-')}`}>{p.stock_status}</span>, p.suggest_restock])} /></section>}
      {tab === 'Expiry alerts' && <section className="card alerts-card"><h2>Expiry alerts</h2><Table heads={['Product', 'Batch', 'Quantity', 'Expiry', 'Status']} rows={data.expiry_alerts.map((b) => [b.name, `#${b.id}`, b.quantity, b.expiry_date, <span className={`status ${b.expiry_status === 'Expired' ? 'out-of-stock' : 'low-stock'}`}>{b.expiry_status}</span>])} /></section>}
      {tab === 'Adjustments' && <section className="card adjustment-card"><h2>Record an adjustment</h2>
        <AdjustmentForm key={adjustmentRevision} products={products} batches={batches} busy={busy} onSubmit={(e) => submit(e, '/api/adjustments')} />
        <h3>Adjustment history</h3><Movements rows={activity.rows} /><Pager data={activity} setFilters={setFilters} /></section>}
      {tab === 'Activity' && <section className="card"><h2>Stock activity</h2><form className="filters" onSubmit={(e) => { e.preventDefault(); const f = new FormData(e.currentTarget); setFilters({ start: f.get('start'), end: f.get('end'), type: f.get('type'), page: 1 }) }}>
        <Input label="Type" name="type" value={filters.type}><option value="">All</option><option value="stock">Stock</option><option value="adjustment">Adjustment</option></Input>
        <Input label="From" name="start" type="date" value={filters.start} /><Input label="To" name="end" type="date" value={filters.end} /><button>Apply</button></form>
        <Movements rows={activity.rows} /><Pager data={activity} setFilters={setFilters} /></section>}
      {tab === 'Forecast' && <section className="card"><h2>Expected stock use over the next seven days</h2>
        <p className="muted small">Based on recorded Stock Out units over the past 30 days. The daily average includes days with no Stock Out. Stock In, adjustments, and opening quantities are excluded.</p>
        <Table heads={['Product', 'Units in stock now', 'Units taken out in past 30 days', 'Average units taken out per day', 'Expected units taken out in next 7 days', 'Minimum stock target', 'Units to order']}
          rows={data.forecast.map((f) => [f.product.name, f.product.quantity, f.units_out_last_30_days, Number(f.average_units_out_per_day).toFixed(2), f.expected_units_out_next_7_days, f.product.min_stock, f.units_to_order])} />
        <p className="muted small">Expected units taken out is a usage estimate, not an order quantity. Units to order = expected seven-day use + minimum stock target − units in stock now, with a minimum of zero.</p>
      </section>}
      {tab === 'Charts' && <Charts chart={data.charts} />}
      {tab === 'Reports' && <Reports report={report} setReport={setReport} />}
      {tab === 'Scan batch' && <ScanBatch setResult={setScanResult} result={scanResult} setError={setError} />}
      {tab === 'Users' && admin && <section className="card"><h2>Manage users</h2><form className="form-panel" onSubmit={(e) => submit(e, '/api/users')}><h3>Add user</h3>
        <Input label="Username" name="username" required /><Input label="Password" name="password" type="password" required />
        <Input label="Role" name="role"><option value="user">User</option><option value="admin">Admin</option></Input><button disabled={busy}>Add user</button></form>
        <Table heads={['Username', 'Role', 'Active', 'Created', 'Action']} rows={(data.users || []).map((u) => [u.username,
          <select value={u.role} aria-label={`Role for ${u.username}`} onChange={(e) => post(`/api/users/${u.id}/role`, { role: e.target.value }, refresh)}><option value="user">User</option><option value="admin">Admin</option></select>,
          u.is_active ? 'Yes' : 'No', u.created_at || '—', <button className="secondary" disabled={busy || u.id === session.user.id} onClick={() => post(`/api/users/${u.id}/active`, { active: u.is_active ? '0' : '1' }, refresh)}>{u.is_active ? 'Disable' : 'Enable'}</button>])} /></section>}
      </>}
      </main></>}
  </div>
}

function Pager({ data, setFilters }) { return <div className="pager"><button className="secondary" disabled={data.page <= 1} onClick={() => setFilters((f) => ({ ...f, page: data.page - 1 }))}>Previous</button><span>Page {data.page} of {data.page_count} · {data.total} records</span><button className="secondary" disabled={data.page >= data.page_count} onClick={() => setFilters((f) => ({ ...f, page: data.page + 1 }))}>Next</button></div> }
function StockForm({ product, batches, action, busy, onSubmit, onCancel }) {
  const [expiryMode, setExpiryMode] = useState('')
  const incoming = action === 'IN'
  return <><h2>{product.name}</h2><p className="muted">{product.quantity} total units available</p>
    <form className="grid-form stock-entry-form" onSubmit={onSubmit}>
      <input type="hidden" name="action" value={action} />
      <Input label="Quantity" name="amount" type="number" min="1" step="1" value="1" required />
      {incoming ? <>
        <label>Expiry for this delivery<select name="expiry_mode" value={expiryMode} onChange={(e) => setExpiryMode(e.target.value)} required>
          <option value="">Choose expiry tracking</option><option value="dated">Has an expiry date</option><option value="none">No expiry / date unknown</option>
        </select></label>
        {expiryMode === 'dated' && <Input label="Delivery expiry date" name="expiry_date" type="date" required />}
        <p className="muted small adjustment-help">This receipt keeps its own expiry date. Deliveries with the same date are grouped in one batch; different dates stay separate.</p>
      </> : <>
        <label>Issue from batch<select name="batch_id"><option value="">Automatic: earliest expiry first</option>
          {batches.map((b) => <option key={b.id} value={b.id}>Batch #{b.id} — {b.quantity} units — {b.expiry_date || 'No expiry'}</option>)}
        </select></label>
        <p className="muted small adjustment-help">Automatic uses the earliest-expiring stock first, then stock with no expiry date. Choose a batch only if you want to take units from that batch.</p>
      </>}
      <div className="form-buttons stock-form-actions"><button className="btn btn-primary" disabled={busy}>Record stock {incoming ? 'in' : 'out'}</button>
        <button type="button" className="btn btn-ghost" onClick={onCancel}>Back to products</button></div>
    </form></>
}
function AdjustmentForm({ products, batches, busy, onSubmit }) {
  const [productId, setProductId] = useState('')
  const [batchId, setBatchId] = useState('')
  const productBatches = batches.filter((batch) => batch.product_id === Number(productId))
  if (!products.length) return <p className="muted">No products are available to adjust.</p>
  return <form className="grid-form adjustment-entry-form" onSubmit={onSubmit}>
    <input type="hidden" name="direction" value="decrease" />
    <label>Product<select name="product_id" value={productId} onChange={(e) => { setProductId(e.target.value); setBatchId('') }} required>
      <option value="">Choose a product</option>{products.map((item) => <option key={item.id} value={item.id}>{item.name} ({item.quantity} available)</option>)}
    </select></label>
    <Input label="Units to remove" name="amount" type="number" min="1" step="1" value="1" required />
    <label>Reason<select name="reason" defaultValue="" required>
      <option value="">Choose a reason</option><option value="Damaged">Damaged</option><option value="Lost">Lost</option>
    </select></label>
    <label>Remove from batch (optional)
      <select name="batch_id" value={batchId} onChange={(e) => setBatchId(e.target.value)} disabled={!productId}>
        <option value="">Automatic: earliest expiry first</option>
        {productBatches.map((batch) => <option key={batch.id} value={batch.id}>Batch #{batch.id} — {batch.quantity} units — {batch.expiry_date || 'No expiry'}</option>)}
      </select></label>
    <div className="form-buttons adjustment-actions"><button className="btn btn-primary" disabled={busy}>Record adjustment</button></div>
  </form>
}
function ChartCard({ title, chip, description, config, ariaLabel }) {
  const canvas = useRef(null)
  useEffect(() => {
    const instance = new Chart(canvas.current, config)
    return () => instance.destroy()
  }, [config])
  return <article className="card chart-card"><div className="card-head"><h2>{title}</h2><span className="chart-chip">{chip}</span></div>
    <p className="muted small">{description}</p><div className="chart-frame"><canvas ref={canvas} role="img" aria-label={ariaLabel} /></div></article>
}
function Charts({ chart }) {
  const text = '#7d8093'
  const grid = '#f0edf7'
  const noAnimation = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const common = { responsive: true, maintainAspectRatio: false, animation: noAnimation ? false : { duration: 600 } }
  const products = [...chart.products].sort((a, b) => b.value - a.value).slice(0, 8)
  const health = { type: 'doughnut', data: { labels: ['In Stock', 'Low Stock', 'Out of Stock'], datasets: [{ data: chart.status, backgroundColor: ['#7950e9', '#f3bd6c', '#e58b9b'], borderColor: '#fff', borderWidth: 5 }] }, options: { ...common, cutout: '74%', plugins: { legend: { position: 'bottom', labels: { color: text, usePointStyle: true } } } } }
  const value = { type: 'bar', data: { labels: products.map((p) => p.name), datasets: [{ label: 'Stock value', data: products.map((p) => p.value), backgroundColor: '#a38ae9', borderRadius: 5, maxBarThickness: 26 }] }, options: { ...common, indexAxis: 'y', scales: { x: { beginAtZero: true, grid: { color: grid }, ticks: { color: text } }, y: { grid: { display: false }, ticks: { color: text } } }, plugins: { legend: { display: false } } } }
  const category = { type: 'bar', data: { labels: chart.categories.labels, datasets: [{ label: 'Stock units', data: chart.categories.units, backgroundColor: '#a38ae9', borderRadius: 5, maxBarThickness: 38 }] }, options: { ...common, scales: { y: { beginAtZero: true, grid: { color: grid }, ticks: { color: text, precision: 0 } }, x: { grid: { display: false }, ticks: { color: text } } }, plugins: { legend: { display: false } } } }
  const monthly = { type: 'bar', data: { labels: chart.monthly.labels, datasets: [
    { label: 'Stock In', data: chart.monthly.incoming, backgroundColor: '#7950e9', borderRadius: 4 },
    { label: 'Stock Out', data: chart.monthly.outgoing, backgroundColor: '#c6b4ef', borderRadius: 4 },
  ] }, options: { ...common, scales: { y: { beginAtZero: true, grid: { color: grid }, ticks: { color: text, precision: 0 } }, x: { grid: { display: false }, ticks: { color: text, maxRotation: 45 } } }, plugins: { legend: { position: 'bottom', labels: { color: text, usePointStyle: true } } } } }
  return <><section className="dashboard-charts">
    <ChartCard title="Stock health" chip="Products" description="Products by current stock status." config={health} ariaLabel="Product counts by stock status" />
    <ChartCard title="Inventory value by product" chip="Top 8" description="Price × quantity in INR." config={value} ariaLabel="Eight highest product stock values" />
    <ChartCard title="Stock by category" chip="Units" description="Current quantities grouped by product category." config={category} ariaLabel="Current stock units by category" />
    <ChartCard title="Monthly stock in vs out" chip="12 months" description="Recorded units moved per month, including the current month." config={monthly} ariaLabel="Monthly incoming and outgoing stock units" />
  </section><section className="card"><details><summary>View chart data</summary>
    <h3>Stock health</h3><p>In stock: {chart.status[0]} · Low stock: {chart.status[1]} · Out of stock: {chart.status[2]}</p>
    <h3>Stock by category</h3><Table heads={['Category', 'Units']} rows={chart.categories.labels.map((label, i) => [label, chart.categories.units[i]])} />
    <h3>Monthly stock in vs out</h3><Table heads={['Month', 'Stock in', 'Stock out']} rows={chart.monthly.labels.map((month, i) => [month, chart.monthly.incoming[i], chart.monthly.outgoing[i]])} />
    <h3>Inventory value by product</h3><Table heads={['Product', 'Value (INR)']} rows={products.map((p) => [p.name, money(p.value)])} />
  </details></section></>
}
function Reports({ report, setReport }) {
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [result, setResult] = useState({ headers: [], rows: [] })
  const [error, setError] = useState('')
  useEffect(() => {
    if (!error) return undefined
    const timer = window.setTimeout(() => setError(''), 2000)
    return () => window.clearTimeout(timer)
  }, [error])
  useEffect(() => {
    const params = new URLSearchParams({ report, start, end })
    fetch(`/api/report?${params}`).then(json).then((value) => { setResult(value); setError('') }).catch((e) => setError(e.message))
  }, [report, start, end])
  const csv = new URLSearchParams({ report, start, end, export: 'csv' })
  const pdf = new URLSearchParams({ report, start, end, export: 'pdf' })
  return <section className="card"><h2>Reports</h2>{error && <p className="error">{error}</p>}
    <div className="filters"><label>Report<select value={report} onChange={(e) => setReport(e.target.value)}>
      <option value="stock">Current stock</option><option value="low-stock">Low stock</option><option value="movement">Movement</option><option value="adjustment">Adjustment</option></select></label>
      {(report === 'movement' || report === 'adjustment') && <><label>From<input type="date" value={start} onChange={(e) => setStart(e.target.value)} /></label>
        <label>To<input type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></label></>}
      <a className="button-link" href={`/reports?${csv}`}>Download CSV</a><a className="button-link" href={`/api/report?${pdf}`}>Download PDF</a></div>
    <Table heads={result.headers} rows={result.rows} />
  </section>
}
function ScanBatch({ result, setResult, setError }) {
  const [code, setCode] = useState('')
  async function lookup(code) {
    const match = /^SI-BATCH-([1-9][0-9]{0,17})$/i.exec(code.trim())
    if (!match) { setError('Enter a batch code such as SI-BATCH-6.'); return }
    try { setError(''); setResult(await json(await fetch(`/api/batches/${match[1]}`))) } catch (e) { setError(e.message) }
  }
  useEffect(() => {
    let active = true
    let scanner
    const start = () => {
      if (!active || !window.Html5QrcodeScanner) return
      scanner = new window.Html5QrcodeScanner('qr-reader', { fps: 10, qrbox: 220 }, false)
      scanner.render((decoded) => { setCode(decoded); lookup(decoded) })
    }
    let script = document.getElementById('qr-library')
    if (window.Html5QrcodeScanner) start()
    else {
      if (!script) {
        script = document.createElement('script')
        script.id = 'qr-library'
        script.src = '/html5-qrcode-2.3.8.min.js'
        document.head.appendChild(script)
      }
      script.addEventListener('load', start)
    }
    return () => {
      active = false
      script?.removeEventListener('load', start)
      if (scanner) Promise.resolve(scanner.clear()).catch(() => {})
    }
  }, [])
  return <section className="card scan-batch-card"><h2>Scan batch</h2><p>Use the camera, upload a QR image, or enter its code.</p><div id="qr-reader" />
    <form className="filters" onSubmit={(e) => { e.preventDefault(); lookup(code) }}>
      <label>Batch code<input name="code" value={code} onChange={(e) => setCode(e.target.value)} placeholder="SI-BATCH-6" required /></label>
      <button>Find batch</button></form>
    {result && <div className="form-panel"><h3>{result.name} · Batch #{result.id}</h3><p><code>SI-BATCH-{result.id}</code></p><p>Remaining: {result.quantity} · Expiry: {result.expiry_date || 'No expiry'} · {result.expiry_status}</p><img className="qr-large" src={`/batches/${result.id}/qr.png`} alt={`QR for batch ${result.id}`} /></div>}
  </section>
}
