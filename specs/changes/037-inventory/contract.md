# Inventory Companion · format 1

The private listener serves `/inventory-device/v1/`. Use the Mac's private HTTPS origin and send an Inventory enrollment in `Authorization: Bearer <token>`. Keep the token in Keychain. Device enrollments do not grant access to the operator interface, inference or Creator.

## Reading

`GET snapshot` returns the entire set currently visible to that enrollment. Replace the previous local copy on success, including when the set is empty. The owner sees all inventories. A partner sees only inventories explicitly shared with that enrollment.

```json
{
  "format": 1,
  "role": "partner",
  "inventories": [
    {
      "id": "pantry",
      "name": "Pantry",
      "items": [
        {
          "id": "rice-id", "revision": 3, "name": "Rice",
          "quantity": 0.5, "unit": "kg", "location": "Top shelf",
          "notes": "Brown", "minimum": 1, "expires": null,
          "confirmed": 1798891200, "confirmed_by": "owner",
          "flags": ["low"]
        }
      ]
    }
  ]
}
```

IDs are opaque strings. Quantities and optional minimums are nonnegative numbers. An optional expiry is a local calendar date in YYYY-MM-DD format. Confirmation time is in Unix seconds. A confirmation can also be absent, in which case both confirmation fields are null. Flag values are `low` (zero or below target), `soon` (within seven days), `expired` (date passed) and `check` (never confirmed or last confirmed at least 30 days ago). The Mac computes flags at refresh time.

## Updating

`POST mutate` accepts a JSON object. Send a new request UUID for each intentional action and reuse it with the identical body on retry. The success response is a fresh snapshot. A repeated request must not add or change the item a second time.

```json
{
  "request_id": "41E7840A-E02E-4CA7-880D-6DC4DBFBB141",
  "inventory_id": "pantry",
  "action": "add",
  "item": {
    "name": "Rice", "quantity": 0.5, "unit": "kg", "location": "Top shelf",
    "notes": "Brown", "minimum": 1, "expires": null
  }
}
```

For `edit`, send the same fields with `action` set to `edit` and include `item_id` and `revision` at the top level. To record that a person has checked the item in place, use the following shape.

```json
{
  "request_id": "C473165E-68A8-4C36-83B2-5398ACDB5985",
  "inventory_id": "pantry", "action": "confirm", "item_id": "rice-id", "revision": 3
}
```

An edit clears the previous confirmation. The server alone assigns confirmation time, role and revision. Removal and access management are Mac operations.

## Failures

Errors have a string `error` property. Refresh after a conflict (409) before reapplying an edit. Reject invalid fields (400), missing or revoked credentials (401) and out-of-scope writes (403). Clear the device's cached copy on revoked access, disconnect or change of identity. A connectivity failure keeps the last good snapshot with its original refresh time. Revocation prevents future access but cannot erase a copy on a disconnected phone.
