# Clinical and operational governance

## Ownership

The pharmacy owner owns business configuration and statutory records. The designated pharmacist owns dispensing policy, Schedule H1/X review, controlled-medicine access, and exception approval. The technical operator owns availability, backup, patching, and access provisioning.

## Change control

Every release must have a version, migration notes, test evidence, rollback/restore instructions, and an identified reviewer. Changes affecting billing, batch selection, GST, controlled medicines, or patient records require pharmacist acceptance before deployment. Emergency fixes are documented retrospectively within one business day.

## Human-in-the-loop rules

FEFO is an allocation rule, not a clinical decision. Pharmacists may override operational choices only through a recorded reason. AI output is advisory, must be visibly labelled, and requires human review before stock inward, substitution, or a patient-facing action.

## Incident response

Stop dispensing if stock, price, expiry, prescription, or register integrity is uncertain. Preserve the audit trail, notify the owner and pharmacist, restore from a known-good backup only after preserving evidence, and record corrective action in the incident log.
