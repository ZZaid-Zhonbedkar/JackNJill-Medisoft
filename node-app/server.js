#!/usr/bin/env node
/* Production core: the browser is only a client. SQLite is the source of truth. */
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const { spawnSync } = require('node:child_process');

const port = Number(process.env.PORT || 3000);
const root = path.join(__dirname, 'public');
const dataDir = path.join(__dirname, 'data');
const dbFile = path.join(dataDir, 'medisoft.sqlite');
fs.mkdirSync(dataDir, { recursive: true });
const schema = fs.readFileSync(path.join(__dirname, '../shared/schema.sql'), 'utf8');

function sqlQuote(value) { return value === null || value === undefined ? 'NULL' : `'${String(value).replaceAll("'", "''")}'`; }
function run(sql, json = false) {
  const args = json ? ['-json', dbFile, sql] : [dbFile, sql];
  const result = spawnSync('sqlite3', args, { encoding: 'utf8', maxBuffer: 8 * 1024 * 1024 });
  if (result.status !== 0) throw new Error(result.stderr.trim() || 'Database error');
  return json ? (result.stdout.trim() ? JSON.parse(result.stdout) : []) : result.stdout;
}
run(schema);
function passwordHash(password, salt = crypto.randomBytes(16).toString('hex')) { return `${salt}:${crypto.scryptSync(password, salt, 64).toString('hex')}`; }
function verifyPassword(password, stored) { const [salt, expected] = String(stored).split(':'); const actual = crypto.scryptSync(password, salt, 64).toString('hex'); return crypto.timingSafeEqual(Buffer.from(actual), Buffer.from(expected)); }
if (!run("SELECT 1 FROM users WHERE username='admin' LIMIT 1", true).length) run(`INSERT INTO users(username,display_name,password_hash,role) VALUES ('admin','Pharmacy Owner',${sqlQuote(passwordHash(process.env.MEDISOFT_ADMIN_PASSWORD || 'ChangeMeImmediately!'))},'OWNER')`);
if (!run('SELECT 1 FROM medicines LIMIT 1', true).length) run(`INSERT INTO medicines(drug_name,salt_composition,barcode,schedule,pack_size,unit_label,reorder_level) VALUES ('Paracetamol 500','Paracetamol 500mg','8901234567891','OTC',10,'tablet',20),('Amoxyclav 625','Amoxicillin 500mg + Clavulanic Acid 125mg','8901234567890','H',10,'tablet',20),('Alprax 0.5','Alprazolam 0.5mg','8901234567892','H1',10,'tablet',10); INSERT INTO batches(medicine_id,batch_no,mfg_date,expiry_date,total_units,mrp_paise,ptr_paise,pts_paise,gst_slab,hsn_code) VALUES (1,'PCM26B','2026-01-01','2028-01-31',600,3500,2800,2500,12,'30049099'),(2,'AC625A','2026-01-01','2027-08-31',240,21500,17000,16000,12,'30049099'),(3,'ALP25C','2025-04-01','2027-03-31',80,12500,9500,9000,12,'30049099');`);

function send(res, status, body, type = 'application/json') { res.writeHead(status, { 'Content-Type': type, 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' }); res.end(type === 'application/json' ? JSON.stringify(body) : body); }
function readBody(req) { return new Promise((resolve, reject) => { let body = ''; req.on('data', chunk => { body += chunk; if (body.length > 2_000_000) req.destroy(); }); req.on('end', () => { try { resolve(body ? JSON.parse(body) : {}); } catch { reject(new Error('Invalid JSON')); } }); req.on('error', reject); }); }
function token(req) { const value = req.headers.authorization || ''; return value.startsWith('Bearer ') ? value.slice(7) : ''; }
function actor(req) { const raw = token(req); if (!raw) return null; const hash = crypto.createHash('sha256').update(raw).digest('hex'); const rows = run(`SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token_hash=${sqlQuote(hash)} AND s.expires_at > datetime('now') AND u.is_active=1`, true); return rows[0] || null; }
function requireActor(req, res, roles = []) { const user = actor(req); if (!user) { send(res, 401, { error: 'Authentication required' }); return null; } if (roles.length && !roles.includes(user.role)) { send(res, 403, { error: 'This role cannot perform that action' }); return null; } return user; }
function normalizeInventory(q) { const needle = String(q || '').trim(); const where = needle ? `WHERE m.drug_name LIKE ${sqlQuote('%' + needle + '%')} OR m.salt_composition LIKE ${sqlQuote('%' + needle + '%')} OR m.barcode=${sqlQuote(needle)}` : ''; return run(`SELECT m.id,m.drug_name,m.salt_composition,m.barcode,m.schedule,m.pack_size,m.unit_label,b.id batch_id,b.batch_no,b.expiry_date,b.total_units,b.mrp_paise,b.ptr_paise,b.pts_paise,b.gst_slab,b.hsn_code,b.status FROM medicines m JOIN batches b ON b.medicine_id=m.id AND b.status!='QUARANTINED' ${where} ORDER BY b.expiry_date ASC LIMIT 50`, true); }
function updateBatchStatuses() { run("UPDATE batches SET status='QUARANTINED' WHERE expiry_date < date('now') AND status!='QUARANTINED'; UPDATE batches SET status='NEAR_EXPIRY' WHERE expiry_date >= date('now') AND expiry_date <= date('now','+90 day') AND total_units > 0 AND status='ACTIVE'; UPDATE batches SET status='DEPLETED' WHERE total_units=0 AND status!='QUARANTINED';"); }
function checkout(payload, user) {
  const items = Array.isArray(payload.items) ? payload.items : [];
  if (!items.length) throw Object.assign(new Error('Cart is empty'), { status: 400 });
  const required = ['patient_name', 'patient_mobile', 'doctor_name', 'doctor_reg_no', 'prescription_ref'];
  try {
    const selected = [];
    for (const requested of items) {
      const qty = Number(requested.quantity); if (!Number.isInteger(qty) || qty < 1) throw Object.assign(new Error('Quantity must be a positive whole number'), { status: 422 });
      const rows = run(`SELECT m.*,b.id batch_id,b.batch_no,b.expiry_date,b.total_units,b.mrp_paise,b.gst_slab,b.status FROM medicines m JOIN batches b ON b.medicine_id=m.id WHERE m.id=${Number(requested.medicine_id)} AND b.total_units>=${qty} AND b.status NOT IN ('QUARANTINED','DEPLETED') AND b.expiry_date>=date('now') ORDER BY b.expiry_date ASC LIMIT 1`, true);
      if (!rows[0]) throw Object.assign(new Error('No usable FEFO batch has enough stock'), { status: 409 });
      const item = rows[0]; if (['H1', 'X'].includes(item.schedule) && required.some(field => !String(payload[field] || '').trim())) throw Object.assign(new Error('Schedule H1/X sales require complete prescription details'), { status: 422 });
      selected.push({ item, qty });
    }
    const billNo = `BILL-${new Date().toISOString().slice(0, 10).replaceAll('-', '')}-${crypto.randomInt(1000, 9999)}`;
    let subtotal = 0; let gst = 0;
    for (const { item, qty } of selected) { subtotal += Math.round(item.mrp_paise * qty / item.pack_size); gst += Math.round(item.mrp_paise * qty / item.pack_size * item.gst_slab / 100); }
    const billIdSql = `(SELECT id FROM bills WHERE bill_no=${sqlQuote(billNo)})`;
    const writes = [`INSERT INTO bills(bill_no,patient_name,patient_mobile,doctor_name,doctor_reg_no,prescription_ref,subtotal_paise,gst_paise,total_paise) VALUES (${sqlQuote(billNo)},${sqlQuote(payload.patient_name)},${sqlQuote(payload.patient_mobile)},${sqlQuote(payload.doctor_name)},${sqlQuote(payload.doctor_reg_no)},${sqlQuote(payload.prescription_ref)},${subtotal},${gst},${subtotal + gst})`];
    for (const { item, qty } of selected) { const line = Math.round(item.mrp_paise * qty / item.pack_size); const lineGst = Math.round(line * item.gst_slab / 100); writes.push(`UPDATE batches SET total_units=total_units-${qty} WHERE id=${item.batch_id} AND total_units>=${qty}; SELECT CASE WHEN changes()=0 THEN RAISE(ABORT,'insufficient stock') END; INSERT INTO bill_items(bill_id,medicine_id,batch_id,quantity,unit_price_paise,gst_paise) VALUES (${billIdSql},${item.id},${item.batch_id},${qty},${Math.round(item.mrp_paise/item.pack_size)},${lineGst}); INSERT INTO stock_movements(batch_id,quantity_delta,movement_type,reference,actor_user_id) VALUES (${item.batch_id},-${qty},'SALE',${sqlQuote(billNo)},${user.id});`); }
    writes.push(`INSERT INTO audit_log(action,entity_type,entity_id,reason,actor) VALUES ('SALE','BILL',${billIdSql},'POS checkout',${sqlQuote(user.username)})`);
    run(`BEGIN IMMEDIATE;${writes.join('')}COMMIT;`); return { bill_no: billNo, subtotal_paise: subtotal, gst_paise: gst, total_paise: subtotal + gst };
  } catch (error) { throw error; }
}
function csv(rows) { if (!rows.length) return 'No records\n'; const cols = Object.keys(rows[0]); return [cols.join(','), ...rows.map(row => cols.map(key => `"${String(row[key] ?? '').replaceAll('"', '""')}"`).join(','))].join('\n') + '\n'; }
async function route(req, res) {
  const url = new URL(req.url, `http://${req.headers.host}`); const method = req.method;
  try {
    if (url.pathname === '/api/health') return send(res, 200, { ok: true, service: 'medisoft', database: fs.existsSync(dbFile) });
    if (url.pathname === '/api/auth/login' && method === 'POST') { const p = await readBody(req); const user = run(`SELECT * FROM users WHERE username=${sqlQuote(p.username)} AND is_active=1`, true)[0]; if (!user || !verifyPassword(String(p.password || ''), user.password_hash)) return send(res, 401, { error: 'Invalid username or password' }); const raw = crypto.randomBytes(32).toString('hex'); const hash = crypto.createHash('sha256').update(raw).digest('hex'); run(`INSERT INTO sessions(token_hash,user_id,expires_at) VALUES (${sqlQuote(hash)},${user.id},datetime('now','+12 hours'))`); return send(res, 200, { token: raw, user: { id: user.id, username: user.username, display_name: user.display_name, role: user.role } }); }
    if (url.pathname === '/api/auth/me') { const user = requireActor(req, res); if (!user) return; return send(res, 200, { id: user.id, username: user.username, display_name: user.display_name, role: user.role }); }
    if (url.pathname === '/api/inventory' && method === 'GET') { const user = requireActor(req, res); if (!user) return; updateBatchStatuses(); return send(res, 200, { items: normalizeInventory(url.searchParams.get('q')), limit: 50 }); }
    if (url.pathname === '/api/dashboard' && method === 'GET') { const user = requireActor(req, res); if (!user) return; updateBatchStatuses(); const stats = run("SELECT (SELECT COUNT(*) FROM medicines) medicines,(SELECT COALESCE(SUM(total_units),0) FROM batches WHERE status!='QUARANTINED') units,(SELECT COUNT(*) FROM batches WHERE status='NEAR_EXPIRY') near_expiry,(SELECT COUNT(*) FROM batches WHERE status='QUARANTINED') quarantined,(SELECT COALESCE(SUM(total_paise),0) FROM bills WHERE date(created_at)=date('now')) sales", true)[0]; return send(res, 200, stats); }
    if (url.pathname === '/api/checkout' && method === 'POST') { const user = requireActor(req, res, ['OWNER', 'PHARMACIST', 'CASHIER']); if (!user) return; try { return send(res, 201, checkout(await readBody(req), user)); } catch (error) { return send(res, error.status || 500, { error: error.message }); } }
    if (url.pathname === '/api/registers/schedule-h1.csv' && method === 'GET') { const user = requireActor(req, res, ['OWNER', 'PHARMACIST']); if (!user) return; const rows = run("SELECT b.bill_no,b.created_at,b.patient_name,b.patient_mobile,b.doctor_name,b.doctor_reg_no,b.prescription_ref,m.drug_name,bi.quantity,bt.batch_no FROM bills b JOIN bill_items bi ON bi.bill_id=b.id JOIN medicines m ON m.id=bi.medicine_id JOIN batches bt ON bt.id=bi.batch_id WHERE m.schedule IN ('H1','X') ORDER BY b.created_at DESC", true); return send(res, 200, csv(rows), 'text/csv; charset=utf-8'); }
    if (url.pathname === '/api/bills' && method === 'GET') { const user = requireActor(req, res); if (!user) return; return send(res, 200, { bills: run('SELECT * FROM bills ORDER BY created_at DESC LIMIT 50', true) }); }
    const requested = url.pathname === '/' ? '/index.html' : url.pathname; const file = path.normalize(path.join(root, requested)); if (!file.startsWith(root)) return send(res, 403, { error: 'Forbidden' }); fs.readFile(file, (error, data) => { if (error) return send(res, 404, { error: 'Not found' }); const type = { '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8' }[path.extname(file)] || 'application/octet-stream'; send(res, 200, data, type); });
  } catch (error) { console.error(error); send(res, 500, { error: 'Internal server error' }); }
}
http.createServer(route).listen(port, '127.0.0.1', () => console.log(`Medisoft running at http://127.0.0.1:${port}`));
