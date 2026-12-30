# Product design

## Product principles

- The database transaction is authoritative; the UI never decides whether a sale is legal.
- Batch and expiry are visible at the point of selection and on every bill line.
- Paise are integers everywhere in storage and API responses.
- Keyboard-first workflows reduce counter time without hiding compliance fields.
- Search is paginated and debounced so a large catalogue does not overload a low-cost counter terminal.

## Modules

1. POS: search, FEFO batch allocation, loose-unit pricing, prescription capture, bill finalisation, and print integration.
2. Inventory: medicine master, batch inward, supplier traceability, stock adjustments, quarantine, near-expiry queues, and reorder reporting.
3. Compliance: Schedule H1/X register, audit log, controlled access, export, and retention controls.
4. Reports: sales, GST, movement ledger, expiry, dead stock, and purchase reconciliation.
5. AI boundary: OCR and analytics are asynchronous suggestions, never an authority for dispensing.

## Visual language

The current client uses a system font, high-contrast clinical tokens, dark mode, semantic status colours, and tabular numerals. Crimson indicates a stop/review condition; orange indicates near expiry; indigo indicates an AI suggestion rather than a fact.
