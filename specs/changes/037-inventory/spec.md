# Inventory for KI

037-inventory · platform/ki · Scope approved by the operator on 2 January 2027 UTC

Manage belongings in named inventories on the Mac. Two people can check the same pantry while the owner's other inventories stay private. Source targets are `service/ki`, `service/creator`, `service/inventory` and `ios-app/inventory-companion`.

| ID | Acceptance | Verification |
| --- | --- | --- |
| INV-01 | Open Inventory from KI Services. Create named inventories for pantry, wardrobe or other belongings. Search, add, edit, confirm and remove items with quantities, units, location, notes, optional restock levels and dates. SQLite on the Mac persists the authoritative state. | Exercise the Mac UI, restart storage and check item revisions with synthetic data. |
| INV-02 | Enroll an owner phone and at most one partner phone. The owner chooses which inventories the partner can read and update, and can revoke access. Prevent access to private inventories and KI administration. | Check two clients, denied access, revocation, retry and concurrent edits on isolated listeners. |
| INV-03 | Use a native iPhone companion to browse, search, add, update and confirm. Show the last refresh, keep the last successful copy readable offline and require a connection to save. Prevent silent overwrites. | Build for the simulator and check the client against the private API and offline fixtures. |
| INV-04 | Show what needs restocking, is approaching its date or needs confirmation. Ask KI about one inventory and review suggested changes before applying them. Core tracking and rule-based insights work with inference off. | Check calculated hints, model requests, rejected suggestions and explicit approval with synthetic responses. |
| INV-05 | Export one inventory to an Excel workbook on the Mac for sharing without live access. | Verify the selected inventory, quantities, Unicode and safe handling of formula-like text. |
| INV-06 | Register both source owners and a draft iOS catalogue entry. Document private setup, verification and delivery status. | Resolve ownership, check the catalogue, run KI tests, browser checks and strict spec validation. |

This change covers source and isolated verification. Publication, live service rollout, physical signing and installation, opening remote access and sending invitations are separate actions.
