# Security and privacy baseline

## Release gates

1. Set `MEDISOFT_ADMIN_PASSWORD` to a unique secret before first boot; rotate it after provisioning. The bootstrap password must never be used in a customer environment.
2. Put the service behind HTTPS with a private network boundary. The application currently binds to loopback by default; expose it only through an authenticated reverse proxy or a deliberately configured LAN service.
3. Restrict database and backup file permissions to the service account. Never commit `node-app/data/`, exports, prescriptions, or patient data.
4. Use separate accounts for owner, pharmacist, cashier, and inventory staff. Do not share accounts. Review audit logs at least monthly.
5. Back up the SQLite database while using SQLite's backup mechanism or a quiesced copy. Test restoration before go-live and after every schema migration.
6. Define retention, deletion, breach response, vendor access, and patient-request procedures with the pharmacy owner and applicable counsel.

## Data handling

Patient, prescription, doctor, billing, and inventory data are regulated business data. Cloud AI is disabled by default. If enabled, send the minimum necessary data, document the provider and region, redact where possible, and obtain the store owner's approval. No AI response may automatically approve a sale or alter stock.

## Known pre-production work

The current bearer session is a secure starting point for a LAN pilot, but a public deployment still needs HTTPS termination, rate limiting, login attempt monitoring, CSRF strategy if browser cookies are introduced, a secrets manager, dependency scanning, external backup encryption, and an independent security review.
