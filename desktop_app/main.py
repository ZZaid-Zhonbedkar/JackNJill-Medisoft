#!/usr/bin/env python3
"""Native offline-first pharmacy desktop client for Linux.

The scanner field accepts keyboard-wedge USB barcode/QR scanners. A scan ending
in Enter follows the same path as typing a barcode and pressing Enter.
"""
from __future__ import annotations

import os
import sqlite3
import sys
from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFileDialog, QFormLayout, QFrame, QGridLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QPushButton, QSpinBox, QStackedWidget, QTableWidget,
    QTableWidgetItem, QTabWidget, QTextEdit, QVBoxLayout, QWidget,
)

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("MEDISOFT_DB", ROOT / "desktop_app" / "medisoft.sqlite"))
SCHEMA_PATH = ROOT / "shared" / "schema.sql"


class Database:
    def __init__(self) -> None:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(DB_PATH)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=NORMAL")
        self.connection.execute("PRAGMA cache_size=-16000")
        self.connection.executescript(SCHEMA_PATH.read_text())
        self.seed()

    def seed(self) -> None:
        if self.connection.execute("SELECT 1 FROM medicines LIMIT 1").fetchone():
            return
        medicines = [
            ("Paracetamol 500", "Paracetamol 500mg", "8901234567891", "OTC", 10, "tablet", 20),
            ("Amoxyclav 625", "Amoxicillin 500mg + Clavulanic Acid 125mg", "8901234567890", "H", 10, "tablet", 20),
            ("Alprax 0.5", "Alprazolam 0.5mg", "8901234567892", "H1", 10, "tablet", 10),
        ]
        self.connection.executemany("""INSERT INTO medicines
            (drug_name,salt_composition,barcode,schedule,pack_size,unit_label,reorder_level)
            VALUES (?,?,?,?,?,?,?)""", medicines)
        batches = [(1, "PCM26B", "2026-01-01", "2028-01-31", 600, 3500, 2800, 2500, 12, "30049099"),
                   (2, "AC625A", "2026-01-01", "2027-08-31", 240, 21500, 17000, 16000, 12, "30049099"),
                   (3, "ALP25C", "2025-04-01", "2027-03-31", 80, 12500, 9500, 9000, 12, "30049099")]
        self.connection.executemany("""INSERT INTO batches
            (medicine_id,batch_no,mfg_date,expiry_date,total_units,mrp_paise,ptr_paise,pts_paise,gst_slab,hsn_code)
            VALUES (?,?,?,?,?,?,?,?,?,?)""", batches)
        self.connection.commit()

    def query(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        return self.connection.execute(sql, args).fetchall()

    def execute(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        cursor = self.connection.execute(sql, args)
        self.connection.commit()
        return cursor

    def close(self) -> None:
        self.connection.close()


def money(paise: int) -> str:
    return f"₹{paise / 100:,.2f}"


class StatCard(QFrame):
    def __init__(self, title: str, value: str, colour: str = "#0f766e") -> None:
        super().__init__()
        self.setObjectName("statCard")
        layout = QVBoxLayout(self)
        label = QLabel(title.upper())
        label.setObjectName("statLabel")
        number = QLabel(value)
        number.setObjectName("statValue")
        number.setStyleSheet(f"color:{colour}")
        layout.addWidget(label)
        layout.addWidget(number)
        self.number = number


class Dashboard(QWidget):
    def __init__(self, db: Database) -> None:
        super().__init__()
        self.db = db
        layout = QVBoxLayout(self)
        title = QLabel("Operations dashboard")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        self.cards = QHBoxLayout()
        self.sales = StatCard("Today’s sales", "₹0.00")
        self.stock = StatCard("Units in stock", "0", "#2563eb")
        self.expiry = StatCard("Near expiry", "0", "#ea580c")
        self.out = StatCard("Out of stock", "0", "#e11d48")
        for card in (self.sales, self.stock, self.expiry, self.out):
            self.cards.addWidget(card)
        layout.addLayout(self.cards)
        split = QHBoxLayout()
        self.alerts = QListWidget()
        self.alerts.setMinimumHeight(230)
        box = QGroupBox("Needs attention")
        box_layout = QVBoxLayout(box)
        box_layout.addWidget(self.alerts)
        split.addWidget(box)
        quick = QGroupBox("Daily workflow")
        ql = QVBoxLayout(quick)
        ql.addWidget(QLabel("• Receive supplier invoices before selling new stock"))
        ql.addWidget(QLabel("• Review near-expiry batches and supplier returns"))
        ql.addWidget(QLabel("• Generate reorder list from low-stock medicines"))
        ql.addWidget(QLabel("• Close the day after cash and card reconciliation"))
        ql.addStretch()
        split.addWidget(quick)
        layout.addLayout(split)
        layout.addStretch()
        self.refresh()

    def refresh(self) -> None:
        self.db.execute("UPDATE batches SET status='QUARANTINED' WHERE expiry_date < date('now') AND status!='QUARANTINED'")
        stats = self.db.query("""SELECT
            (SELECT COALESCE(SUM(total_paise),0) FROM bills WHERE date(created_at)=date('now')) sales,
            (SELECT COALESCE(SUM(total_units),0) FROM batches WHERE status NOT IN ('QUARANTINED','DEPLETED')) stock,
            (SELECT COUNT(*) FROM batches WHERE status='NEAR_EXPIRY' OR (expiry_date BETWEEN date('now') AND date('now','+90 day'))) expiry,
            (SELECT COUNT(*) FROM medicines m WHERE NOT EXISTS (SELECT 1 FROM batches b WHERE b.medicine_id=m.id AND b.total_units>0 AND b.status!='QUARANTINED')) out""")[0]
        self.sales.number.setText(money(stats["sales"]))
        self.stock.number.setText(f"{stats['stock']:,}")
        self.expiry.number.setText(str(stats["expiry"]))
        self.out.number.setText(str(stats["out"]))
        self.alerts.clear()
        low = self.db.query("""SELECT m.drug_name, COALESCE(SUM(b.total_units),0) units, m.reorder_level
            FROM medicines m LEFT JOIN batches b ON b.medicine_id=m.id AND b.status!='QUARANTINED'
            GROUP BY m.id HAVING units <= m.reorder_level ORDER BY units""")
        for row in low:
            QListWidgetItem(f"REORDER  {row['drug_name']} — {row['units']} units (min {row['reorder_level']})", self.alerts)
        expiring = self.db.query("SELECT m.drug_name,b.batch_no,b.expiry_date,b.total_units FROM medicines m JOIN batches b ON b.medicine_id=m.id WHERE b.expiry_date BETWEEN date('now') AND date('now','+90 day') ORDER BY b.expiry_date LIMIT 8")
        for row in expiring:
            QListWidgetItem(f"EXPIRY   {row['drug_name']} / {row['batch_no']} — {row['expiry_date']} ({row['total_units']} units)", self.alerts)
        if not low and not expiring:
            QListWidgetItem("No urgent stock alerts.", self.alerts)


class Billing(QWidget):
    def __init__(self, db: Database, notify) -> None:
        super().__init__()
        self.db = db
        self.notify = notify
        self.cart: list[dict] = []
        root = QVBoxLayout(self)
        header = QHBoxLayout()
        title = QLabel("Sales billing")
        title.setObjectName("pageTitle")
        header.addWidget(title)
        header.addStretch()
        self.bill_type = QComboBox()
        self.bill_type.addItems(["Retail cash bill", "Credit / udhaar bill", "Wholesale bill", "Quotation"])
        header.addWidget(self.bill_type)
        root.addLayout(header)
        scan_row = QHBoxLayout()
        self.scan = QLineEdit()
        self.scan.setPlaceholderText("Scan barcode / QR code or type medicine name, then press Enter")
        self.scan.setObjectName("scannerInput")
        self.scan.returnPressed.connect(self.add_from_scan)
        scan_row.addWidget(self.scan)
        add = QPushButton("Find medicine")
        add.clicked.connect(self.add_from_scan)
        scan_row.addWidget(add)
        root.addLayout(scan_row)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Medicine", "Batch", "Expiry", "Qty", "Rate", "GST", "Amount"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        root.addWidget(self.table)
        bottom = QHBoxLayout()
        self.prescription = QLineEdit()
        self.prescription.setPlaceholderText("Prescription reference (required for H1 / X medicines)")
        bottom.addWidget(self.prescription, 1)
        self.total = QLabel("Total ₹0.00")
        self.total.setObjectName("totalLabel")
        bottom.addWidget(self.total)
        remove = QPushButton("Remove line")
        remove.clicked.connect(self.remove_line)
        bottom.addWidget(remove)
        checkout = QPushButton("Save & print bill  (F12)")
        checkout.setObjectName("primaryButton")
        checkout.clicked.connect(self.checkout)
        bottom.addWidget(checkout)
        root.addLayout(bottom)
        self.scan.setFocus()

    def add_from_scan(self) -> None:
        value = self.scan.text().strip()
        if not value:
            return
        rows = self.db.query("""SELECT m.*,b.id batch_id,b.batch_no,b.expiry_date,b.total_units,b.mrp_paise,b.gst_slab,b.status
            FROM medicines m JOIN batches b ON b.medicine_id=m.id
            WHERE (m.barcode=? OR m.drug_name LIKE ? OR m.salt_composition LIKE ?)
              AND b.total_units>0 AND b.status NOT IN ('QUARANTINED','DEPLETED') AND b.expiry_date>=date('now')
            ORDER BY b.expiry_date LIMIT 1""", (value, f"%{value}%", f"%{value}%"))
        self.scan.clear()
        if not rows:
            self.notify(f"No usable stock found for: {value}", True)
            return
        item = dict(rows[0])
        for line in self.cart:
            if line["medicine_id"] == item["id"] and line["batch_id"] == item["batch_id"]:
                if line["quantity"] < item["total_units"]:
                    line["quantity"] += 1
                break
        else:
            self.cart.append({"medicine_id": item["id"], "batch_id": item["batch_id"], "quantity": 1, "item": item})
        self.render_cart()
        self.scan.setFocus()

    def render_cart(self) -> None:
        self.table.setRowCount(0)
        total = 0
        for line in self.cart:
            item = line["item"]
            qty = line["quantity"]
            amount = round(item["mrp_paise"] * qty / item["pack_size"])
            total += amount + round(amount * item["gst_slab"] / 100)
            row = self.table.rowCount()
            self.table.insertRow(row)
            values = [item["drug_name"], item["batch_no"], item["expiry_date"], str(qty), money(round(item["mrp_paise"] / item["pack_size"])), f"{item['gst_slab']}%", money(amount)]
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(value))
        self.total.setText(f"Total {money(total)}")

    def remove_line(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self.cart):
            self.cart.pop(row)
            self.render_cart()

    def checkout(self) -> None:
        if not self.cart:
            self.notify("Add a medicine before saving a bill", True)
            return
        controlled = any(line["item"]["schedule"] in ("H1", "X") for line in self.cart)
        if controlled and not self.prescription.text().strip():
            self.notify("Prescription reference is required for Schedule H1/X medicines", True)
            return
        try:
            with self.db.connection:
                total = 0
                for line in self.cart:
                    item, qty = line["item"], line["quantity"]
                    amount = round(item["mrp_paise"] * qty / item["pack_size"])
                    total += amount + round(amount * item["gst_slab"] / 100)
                bill_no = f"BILL-{date.today().strftime('%Y%m%d')}-{self.db.query('SELECT COALESCE(MAX(id),0)+1 n FROM bills')[0]['n']:04d}"
                cur = self.db.connection.execute("INSERT INTO bills(bill_no,prescription_ref,subtotal_paise,total_paise) VALUES (?,?,?,?)", (bill_no, self.prescription.text().strip(), total, total))
                bill_id = cur.lastrowid
                for line in self.cart:
                    item, qty = line["item"], line["quantity"]
                    amount = round(item["mrp_paise"] * qty / item["pack_size"])
                    gst = round(amount * item["gst_slab"] / 100)
                    changed = self.db.connection.execute("UPDATE batches SET total_units=total_units-? WHERE id=? AND total_units>=?", (qty, item["batch_id"], qty)).rowcount
                    if changed != 1: raise sqlite3.DatabaseError("insufficient stock")
                    self.db.connection.execute("INSERT INTO bill_items(bill_id,medicine_id,batch_id,quantity,unit_price_paise,gst_paise) VALUES (?,?,?,?,?,?)", (bill_id, item["id"], item["batch_id"], qty, round(item["mrp_paise"] / item["pack_size"]), gst))
                    self.db.connection.execute("INSERT INTO stock_movements(batch_id,quantity_delta,movement_type,reference) VALUES (?,?,?,?)", (item["batch_id"], -qty, "SALE", bill_no))
                self.db.connection.execute("INSERT INTO audit_log(action,entity_type,entity_id,reason) VALUES ('SALE','BILL',?,'Desktop POS checkout')", (bill_id,))
            self.cart.clear()
            self.prescription.clear()
            self.render_cart()
            self.notify(f"{bill_no} saved — {money(total)}")
        except sqlite3.DatabaseError as error:
            self.notify(f"Bill was not saved: {error}", True)


class Inventory(QWidget):
    def __init__(self, db: Database) -> None:
        super().__init__()
        self.db = db
        layout = QVBoxLayout(self)
        title = QLabel("Inventory and batches")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search brand, salt, barcode, batch, or expiry")
        self.search.textChanged.connect(self.refresh)
        row.addWidget(self.search)
        self.filter = QComboBox()
        self.filter.addItems(["All stock", "Low stock", "Near expiry", "Expired / quarantined", "Out of stock"])
        self.filter.currentTextChanged.connect(self.refresh)
        row.addWidget(self.filter)
        layout.addLayout(row)
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels(["Medicine", "Salt", "Batch", "Expiry", "Qty", "MRP", "GST", "Status", "Location"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        layout.addWidget(self.table)
        self.refresh()

    def refresh(self) -> None:
        term = f"%{self.search.text().strip()}%"
        rows = self.db.query("""SELECT m.drug_name,m.salt_composition,m.reorder_level,b.batch_no,b.expiry_date,b.total_units,b.mrp_paise,b.gst_slab,b.status
            FROM medicines m JOIN batches b ON b.medicine_id=m.id
            WHERE (m.drug_name LIKE ? OR m.salt_composition LIKE ? OR m.barcode LIKE ? OR b.batch_no LIKE ?)
            ORDER BY b.expiry_date LIMIT 500""", (term, term, term, term))
        self.table.setRowCount(0)
        for item in rows:
            status = item["status"]
            if item["expiry_date"] < date.today().isoformat(): status = "QUARANTINED"
            if self.filter.currentText() == "Low stock" and item["total_units"] > item["reorder_level"]: continue
            if self.filter.currentText() == "Near expiry" and not (date.today().isoformat() <= item["expiry_date"] <= date.fromordinal(date.today().toordinal()+90).isoformat()): continue
            if self.filter.currentText() == "Expired / quarantined" and status != "QUARANTINED": continue
            if self.filter.currentText() == "Out of stock" and item["total_units"] != 0: continue
            row = self.table.rowCount(); self.table.insertRow(row)
            values = [item["drug_name"], item["salt_composition"], item["batch_no"], item["expiry_date"], str(item["total_units"]), money(item["mrp_paise"]), f"{item['gst_slab']}%", status, "—"]
            for col, value in enumerate(values): self.table.setItem(row, col, QTableWidgetItem(value))


class PurchaseEntry(QWidget):
    def __init__(self, db: Database, notify, refresh_all) -> None:
        super().__init__()
        self.db, self.notify, self.refresh_all = db, notify, refresh_all
        layout = QVBoxLayout(self)
        title = QLabel("Purchase inward / GRN")
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        help_text = QLabel("Receive a supplier invoice batch-wise. Every line becomes traceable stock and can be returned later.")
        help_text.setObjectName("muted")
        layout.addWidget(help_text)
        form = QFormLayout()
        self.invoice = QLineEdit(); self.supplier = QLineEdit(); self.barcode = QLineEdit(); self.name = QLineEdit(); self.batch = QLineEdit(); self.expiry = QLineEdit(); self.qty = QSpinBox(); self.qty.setRange(1, 1_000_000); self.mrp = QDoubleSpinBox(); self.mrp.setRange(0, 10_000_000); self.mrp.setDecimals(2); self.ptr = QDoubleSpinBox(); self.ptr.setRange(0, 10_000_000); self.ptr.setDecimals(2); self.gst = QComboBox(); self.gst.addItems(["0", "5", "12", "18"])
        for label, widget in [("Supplier invoice no.", self.invoice), ("Supplier", self.supplier), ("Barcode", self.barcode), ("Medicine name", self.name), ("Batch no.", self.batch), ("Expiry (YYYY-MM-DD)", self.expiry), ("Quantity (base units)", self.qty), ("MRP per pack (₹)", self.mrp), ("PTR per pack (₹)", self.ptr), ("GST %", self.gst)]: form.addRow(label, widget)
        layout.addLayout(form)
        save = QPushButton("Receive stock")
        save.setObjectName("primaryButton")
        save.clicked.connect(self.receive)
        layout.addWidget(save)
        layout.addStretch()

    def receive(self) -> None:
        if not self.name.text().strip() or not self.batch.text().strip() or not self.expiry.text().strip(): return self.notify("Medicine, batch, and expiry are required", True)
        try:
            expiry = date.fromisoformat(self.expiry.text().strip()).isoformat()
            medicine = self.db.query("SELECT id,pack_size FROM medicines WHERE drug_name=? OR barcode=?", (self.name.text().strip(), self.barcode.text().strip()))
            if medicine: medicine_id, pack_size = medicine[0]["id"], medicine[0]["pack_size"]
            else:
                cur = self.db.execute("INSERT INTO medicines(drug_name,salt_composition,barcode,pack_size) VALUES (?,?,?,?)", (self.name.text().strip(), "Not specified", self.barcode.text().strip() or None, 1)); medicine_id, pack_size = cur.lastrowid, 1
            existing = self.db.query("SELECT id FROM batches WHERE medicine_id=? AND batch_no=?", (medicine_id, self.batch.text().strip()))
            if existing: self.db.execute("UPDATE batches SET total_units=total_units+?,expiry_date=?,mrp_paise=?,ptr_paise=?,gst_slab=?,status='ACTIVE' WHERE id=?", (self.qty.value(), expiry, round(self.mrp.value()*100), round(self.ptr.value()*100), int(self.gst.currentText()), existing[0]["id"]))
            else: self.db.execute("INSERT INTO batches(medicine_id,batch_no,expiry_date,total_units,mrp_paise,ptr_paise,gst_slab) VALUES (?,?,?,?,?,?,?)", (medicine_id, self.batch.text().strip(), expiry, self.qty.value(), round(self.mrp.value()*100), round(self.ptr.value()*100), int(self.gst.currentText())))
            self.notify("Purchase received and stock updated")
            self.refresh_all()
        except ValueError: self.notify("Expiry must use YYYY-MM-DD", True)


class Reports(QWidget):
    def __init__(self, db: Database, notify) -> None:
        super().__init__(); self.db, self.notify = db, notify
        layout = QVBoxLayout(self); title = QLabel("Reports and exports"); title.setObjectName("pageTitle"); layout.addWidget(title)
        for label, sql in [("Today’s sales", "SELECT bill_no,created_at,total_paise FROM bills WHERE date(created_at)=date('now') ORDER BY created_at DESC"), ("Expiry queue", "SELECT m.drug_name,b.batch_no,b.expiry_date,b.total_units FROM medicines m JOIN batches b ON b.medicine_id=m.id WHERE b.expiry_date<=date('now','+90 day') ORDER BY b.expiry_date"), ("Reorder list", "SELECT m.drug_name,COALESCE(SUM(b.total_units),0) stock,m.reorder_level FROM medicines m LEFT JOIN batches b ON b.medicine_id=m.id AND b.status!='QUARANTINED' GROUP BY m.id HAVING stock<=m.reorder_level")]:
            button = QPushButton(f"View {label}"); button.clicked.connect(lambda checked=False, q=sql, n=label: self.show_report(n, q)); layout.addWidget(button)
        export = QPushButton("Export current report as CSV"); export.clicked.connect(self.export_csv); layout.addWidget(export); self.output = QTextEdit(); self.output.setReadOnly(True); layout.addWidget(self.output)

    def show_report(self, name, sql) -> None:
        rows = self.db.query(sql); self.output.setPlainText(name + "\n\n" + "\n".join(" | ".join(str(v) for v in row) for row in rows) if rows else name + "\n\nNo records")

    def export_csv(self) -> None:
        filename, _ = QFileDialog.getSaveFileName(self, "Export report", "medisoft-report.csv", "CSV files (*.csv)")
        if filename: Path(filename).write_text(self.output.toPlainText()); self.notify("Report exported")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__(); self.db = Database(); self.setWindowTitle("Jack n Jill Medisoft — Pharmacy Manager"); self.resize(1400, 850)
        self.setStyleSheet(STYLE)
        central = QWidget(); self.setCentralWidget(central); layout = QVBoxLayout(central)
        top = QHBoxLayout(); brand = QLabel("✚  JACK N JILL  <small>MEDISOFT</small>"); brand.setObjectName("brand"); top.addWidget(brand); top.addStretch(); self.status = QLabel(f"Offline local database · {DB_PATH.name}"); self.status.setObjectName("muted"); top.addWidget(self.status); layout.addLayout(top)
        self.tabs = QTabWidget(); layout.addWidget(self.tabs)
        self.dashboard = Dashboard(self.db); self.billing = Billing(self.db, self.notify); self.inventory = Inventory(self.db); self.purchase = PurchaseEntry(self.db, self.notify, self.refresh); self.reports = Reports(self.db, self.notify)
        for title, widget in [("Dashboard", self.dashboard), ("Sales billing", self.billing), ("Inventory", self.inventory), ("Purchases / GRN", self.purchase), ("Reports", self.reports)]: self.tabs.addTab(widget, title)
        self.tabs.currentChanged.connect(lambda _: self.refresh())
        self.setup_shortcuts()

    def setup_shortcuts(self) -> None:
        for key, index in [("F2", 1), ("F4", 1), ("F6", 2), ("F7", 3), ("F8", 4)]:
            action = QAction(self); action.setShortcut(QKeySequence(key)); action.triggered.connect(lambda checked=False, i=index: self.tabs.setCurrentIndex(i)); self.addAction(action)
        action = QAction("Quit", self); action.setShortcut(QKeySequence("Ctrl+Q")); action.triggered.connect(self.close); self.addAction(action)

    def refresh(self) -> None:
        self.dashboard.refresh(); self.inventory.refresh()

    def notify(self, message: str, error: bool = False) -> None:
        self.status.setText(message); self.status.setStyleSheet("color:#e11d48" if error else "color:#0f766e")
        if error: QMessageBox.warning(self, "Medisoft", message)
        QTimer.singleShot(5000, lambda: self.status.setText(f"Offline local database · {DB_PATH.name}"))

    def closeEvent(self, event) -> None:
        self.db.close(); event.accept()


STYLE = """
QWidget { font-family: Inter, Noto Sans, sans-serif; font-size: 14px; color: #0f172a; background: #f8fafc; }
QMainWindow, QTabWidget::pane { background: #f8fafc; }
#brand { font-size: 20px; font-weight: 800; color: #0f766e; padding: 8px 0; }
#pageTitle { font-size: 26px; font-weight: 750; margin: 8px 0 14px; }
#muted, QLabel#muted { color: #64748b; }
QTabBar::tab { padding: 12px 18px; color: #64748b; background: transparent; }
QTabBar::tab:selected { color: #0f766e; border-bottom: 3px solid #0f766e; font-weight: 700; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit { background: white; border: 1px solid #cbd5e1; border-radius: 6px; padding: 9px; }
#scannerInput { font-size: 17px; padding: 13px; border: 2px solid #0f766e; }
QPushButton { background: white; border: 1px solid #94a3b8; border-radius: 6px; padding: 9px 14px; }
QPushButton:hover { background: #ecfdf5; border-color: #0f766e; }
#primaryButton { background: #0f766e; color: white; border: 0; font-weight: 700; padding: 12px 18px; }
#statCard { background: white; border: 1px solid #e2e8f0; border-radius: 10px; padding: 8px; min-width: 190px; }
#statLabel { color: #64748b; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
#statValue { font-size: 25px; font-weight: 800; padding-top: 8px; }
QTableWidget { background: white; border: 1px solid #e2e8f0; gridline-color: #e2e8f0; alternate-background-color: #f8fafc; }
QHeaderView::section { background: #f1f5f9; padding: 9px; border: 0; font-weight: 700; color: #475569; }
QGroupBox { background: white; border: 1px solid #e2e8f0; border-radius: 8px; margin-top: 10px; padding: 14px; font-weight: 700; }
"""


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Jack n Jill Medisoft")
    window = MainWindow(); window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
