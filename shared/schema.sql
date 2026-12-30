PRAGMA journal_mode = WAL;
PRAGMA synchronous = NORMAL;
PRAGMA cache_size = -16000;

CREATE TABLE IF NOT EXISTS medicines (
  id INTEGER PRIMARY KEY,
  drug_name TEXT NOT NULL,
  salt_composition TEXT NOT NULL,
  barcode TEXT UNIQUE,
  schedule TEXT NOT NULL DEFAULT 'OTC' CHECK (schedule IN ('OTC','H','H1','X')),
  pack_size INTEGER NOT NULL DEFAULT 1 CHECK (pack_size > 0),
  unit_label TEXT NOT NULL DEFAULT 'unit',
  reorder_level INTEGER NOT NULL DEFAULT 10,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS batches (
  id INTEGER PRIMARY KEY,
  medicine_id INTEGER NOT NULL REFERENCES medicines(id),
  batch_no TEXT NOT NULL,
  mfg_date TEXT,
  expiry_date TEXT NOT NULL,
  total_units INTEGER NOT NULL DEFAULT 0 CHECK (total_units >= 0),
  mrp_paise INTEGER NOT NULL CHECK (mrp_paise >= 0),
  ptr_paise INTEGER NOT NULL DEFAULT 0 CHECK (ptr_paise >= 0),
  pts_paise INTEGER NOT NULL DEFAULT 0 CHECK (pts_paise >= 0),
  gst_slab INTEGER NOT NULL DEFAULT 0 CHECK (gst_slab IN (0,5,12,18)),
  hsn_code TEXT,
  status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','NEAR_EXPIRY','QUARANTINED','DEPLETED')),
  UNIQUE(medicine_id, batch_no)
);

CREATE TABLE IF NOT EXISTS bills (
  id INTEGER PRIMARY KEY,
  bill_no TEXT NOT NULL UNIQUE,
  patient_name TEXT,
  patient_mobile TEXT,
  doctor_name TEXT,
  doctor_reg_no TEXT,
  prescription_ref TEXT,
  subtotal_paise INTEGER NOT NULL DEFAULT 0,
  gst_paise INTEGER NOT NULL DEFAULT 0,
  total_paise INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS bill_items (
  id INTEGER PRIMARY KEY,
  bill_id INTEGER NOT NULL REFERENCES bills(id),
  medicine_id INTEGER NOT NULL REFERENCES medicines(id),
  batch_id INTEGER NOT NULL REFERENCES batches(id),
  quantity INTEGER NOT NULL CHECK (quantity > 0),
  unit_price_paise INTEGER NOT NULL,
  gst_paise INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS audit_log (
  id INTEGER PRIMARY KEY,
  action TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  entity_id INTEGER,
  reason TEXT,
  actor TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_medicines_name ON medicines(drug_name);
CREATE INDEX IF NOT EXISTS idx_medicines_salt ON medicines(salt_composition);
CREATE INDEX IF NOT EXISTS idx_medicines_barcode ON medicines(barcode);
CREATE INDEX IF NOT EXISTS idx_batches_expiry ON batches(expiry_date);

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY,
  username TEXT NOT NULL UNIQUE,
  display_name TEXT NOT NULL,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('OWNER','PHARMACIST','CASHIER','INVENTORY')),
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS sessions (
  id INTEGER PRIMARY KEY,
  token_hash TEXT NOT NULL UNIQUE,
  user_id INTEGER NOT NULL REFERENCES users(id),
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS stock_movements (
  id INTEGER PRIMARY KEY,
  batch_id INTEGER NOT NULL REFERENCES batches(id),
  quantity_delta INTEGER NOT NULL,
  movement_type TEXT NOT NULL CHECK (movement_type IN ('PURCHASE','SALE','ADJUSTMENT','RETURN','QUARANTINE')),
  reference TEXT,
  actor_user_id INTEGER REFERENCES users(id),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS suppliers (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  gstin TEXT,
  drug_license_no TEXT,
  phone TEXT,
  address TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_sessions_token ON sessions(token_hash);
CREATE INDEX IF NOT EXISTS idx_movements_batch ON stock_movements(batch_id, created_at);
CREATE INDEX IF NOT EXISTS idx_bills_created ON bills(created_at);

CREATE TRIGGER IF NOT EXISTS prevent_negative_stock
BEFORE UPDATE OF total_units ON batches
WHEN NEW.total_units < 0
BEGIN SELECT RAISE(ABORT, 'insufficient stock'); END;

CREATE TRIGGER IF NOT EXISTS prevent_expired_bill_item
BEFORE INSERT ON bill_items
WHEN (SELECT expiry_date FROM batches WHERE id=NEW.batch_id) < date('now')
  OR (SELECT status FROM batches WHERE id=NEW.batch_id) = 'QUARANTINED'
  OR NEW.quantity > (SELECT total_units FROM batches WHERE id=NEW.batch_id)
BEGIN SELECT RAISE(ABORT, 'batch cannot be sold'); END;
