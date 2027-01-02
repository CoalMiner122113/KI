# Plan

Use KI's authenticated Mac interface and existing optional private device listener for a built-in Inventory service. Keep a separate SQLite file in the KI home. Store named inventories so a shared pantry and a private wardrobe can use the same fields. Check permissions and revisions on the Mac for each write. Keep credentials separate from Creator and the operator account.

The iPhone app reads a local copy and refreshes from the Mac. The service calculates routine checks from counts and dates and uses the local KI model for questions and proposed edits. A workbook download shares a point-in-time copy without creating another user.
