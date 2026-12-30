#!/usr/bin/env node
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');

const root = path.join(__dirname, 'public');
const port = Number(process.env.PORT || 3000);
const sample = [
  { id: 1, drug_name: 'Amoxyclav 625', salt_composition: 'Amoxicillin 500mg + Clavulanic Acid 125mg', barcode: '8901234567890', schedule: 'H', pack_size: 10, unit_label: 'tablet', batches: [{ id: 1, batch_no: 'AC625A', expiry_date: '2027-08-31', total_units: 240, mrp_paise: 21500, gst_slab: 12 }] },
  { id: 2, drug_name: 'Paracetamol 500', salt_composition: 'Paracetamol 500mg', barcode: '8901234567891', schedule: 'OTC', pack_size: 10, unit_label: 'tablet', batches: [{ id: 2, batch_no: 'PCM26B', expiry_date: '2028-01-31', total_units: 600, mrp_paise: 3500, gst_slab: 12 }] },
  { id: 3, drug_name: 'Alprax 0.5', salt_composition: 'Alprazolam 0.5mg', barcode: '8901234567892', schedule: 'H1', pack_size: 10, unit_label: 'tablet', batches: [{ id: 3, batch_no: 'ALP25C', expiry_date: '2027-03-31', total_units: 80, mrp_paise: 12500, gst_slab: 12 }] }
];

function send(res, status, body, type = 'application/json') { res.writeHead(status, { 'Content-Type': type, 'Cache-Control': 'no-store' }); res.end(type === 'application/json' ? JSON.stringify(body) : body); }
function json(req) { return new Promise((resolve, reject) => { let text = ''; req.on('data', chunk => { text += chunk; if (text.length > 1e6) req.destroy(); }); req.on('end', () => { try { resolve(text ? JSON.parse(text) : {}); } catch (error) { reject(error); } }); }); }
function inventory(query) { const q = String(query || '').trim().toLowerCase(); return sample.filter(m => !q || `${m.drug_name} ${m.salt_composition} ${m.barcode}`.toLowerCase().includes(q)).map(m => ({ ...m, batch: m.batches[0] })); }
function serve(req, res) {
  const url = new URL(req.url, `http://${req.headers.host}`);
  if (url.pathname === '/api/health') return send(res, 200, { ok: true, service: 'medisoft-node', timestamp: new Date().toISOString() });
  if (url.pathname === '/api/inventory' && req.method === 'GET') return send(res, 200, { items: inventory(url.searchParams.get('q')).slice(0, 50), limit: 50 });
  if (url.pathname === '/api/checkout' && req.method === 'POST') return json(req).then(payload => {
    const items = Array.isArray(payload.items) ? payload.items : [];
    if (!items.length) return send(res, 400, { error: 'Cart is empty' });
    const selected = items.map(item => ({ ...item, medicine: sample.find(m => m.id === Number(item.medicine_id)) })).filter(item => item.medicine);
    if (selected.length !== items.length) return send(res, 400, { error: 'One or more medicines were not found' });
    for (const item of selected) {
      const batch = item.medicine.batches[0];
      if (new Date(`${batch.expiry_date}T23:59:59`) < new Date()) return send(res, 409, { error: `${item.medicine.drug_name} is expired and cannot be sold` });
      if (batch.total_units < Number(item.quantity)) return send(res, 409, { error: `Insufficient stock for ${item.medicine.drug_name}` });
      if (['H1', 'X'].includes(item.medicine.schedule) && ['patient_name','patient_mobile','doctor_name','doctor_reg_no','prescription_ref'].some(field => !String(payload[field] || '').trim())) return send(res, 422, { error: 'Schedule H1/X sales require complete prescription details' });
    }
    const totals = selected.reduce((acc, item) => { const batch = item.medicine.batches[0]; const qty = Number(item.quantity); const subtotal = Math.round(batch.mrp_paise * qty / item.medicine.pack_size); const gst = Math.round(subtotal * batch.gst_slab / 100); return { subtotal: acc.subtotal + subtotal, gst: acc.gst + gst }; }, { subtotal: 0, gst: 0 });
    return send(res, 201, { bill_no: `BILL-${new Date().toISOString().slice(0,10).replaceAll('-','')}-${crypto.randomInt(1000,9999)}`, ...totals, total: totals.subtotal + totals.gst });
  }).catch(() => send(res, 400, { error: 'Invalid JSON' }));
  const requested = url.pathname === '/' ? '/index.html' : url.pathname;
  const file = path.normalize(path.join(root, requested));
  if (!file.startsWith(root)) return send(res, 403, { error: 'Forbidden' });
  fs.readFile(file, (error, data) => { if (error) return send(res, 404, { error: 'Not found' }); const ext = path.extname(file); const types = { '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8', '.js': 'text/javascript; charset=utf-8' }; send(res, 200, data, types[ext] || 'application/octet-stream'); });
}
http.createServer(serve).listen(port, () => console.log(`Medisoft running at http://localhost:${port}`));
