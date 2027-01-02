"""INV-01 through INV-05. Isolated Mac and iPhone listeners, synthetic items and inference."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
import uuid
from zipfile import ZipFile

from ki import inventory
from ki.engine import Hub
from ki.server import DeviceHandler, Handler


def mutation(target, action="add", **values):
    return dict(inventory_id=target, request_id=str(uuid.uuid4()), action=action, **values)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.hub = Hub(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.hub.db.close)
        self.hub.setting("companion_host", "mac.fixture.ts.net")
        self.mac = self.listen(Handler)
        self.device = self.listen(DeviceHandler)
        self.mac.key, self.mac.client = "operator-fixture", "inference-fixture"
        self.mac.device_port = self.device.server_port
        self.pantry, self.wardrobe = [row["id"] for row in self.admin()["inventories"]]
        self.owner = self.admin("access", dict(action="enroll", role="owner"))["token"]
        enrollment = self.admin("access", dict(action="enroll", role="partner"))
        self.partner = enrollment["token"]
        self.partner_id = next(d["id"] for d in enrollment["devices"] if d["role"] == "partner")

    def listen(self, handler):
        server = self.enterContext(ThreadingHTTPServer(("127.0.0.1", 0), handler))
        server.hub = self.hub
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server

    def request(self, server, path, token, body=None, code=200, **headers):
        if token:
            headers["Authorization"] = "Bearer " + token
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=8)
        try:
            data = json.dumps(body).encode() if body is not None else None
            connection.request("POST" if data else "GET", path, data, headers)
            response = connection.getresponse()
            result = response.read()
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            if code is None:
                return response.status
            self.assertEqual(response.status, code, path)
            if code == 200 and path.endswith("/export"):
                self.assertEqual(response.getheader("Content-Type"),
                                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                return result
            result = json.loads(result)
            if code >= 400:
                self.assertIsInstance(result["error"], str)
            return result
        finally:
            connection.close()

    def admin(self, route="snapshot", body=None, **options):
        return self.request(self.mac, inventory.ADMIN + route, self.mac.key, body, **options)

    def phone(self, token, body=None, **options):
        options.setdefault("Host", "mac.fixture.ts.net")
        route = "mutate" if body is not None else "snapshot"
        return self.request(self.device, inventory.DEVICE + route, token, body, **options)

    def share(self, shared=True, code=200):
        self.admin("access", dict(action="share", role="partner", device_id=self.partner_id,
                                  inventory_id=self.pantry, shared=shared), code=code)

    def test_named_inventory_validation_and_persistence(self):
        self.admin("create", {"name": "  "}, code=400)
        self.admin("create", {"name": "pAntry"}, code=409)
        created = self.admin("create", {"name": "Electronics"})["inventories"][-1]
        target = created["id"]
        for invalid in ({"name": ""}, {"quantity": -1}, {"quantity": True}, {"quantity": 1e10},
                        {"expires": "2026-02-29"}, {"minimum": -1}, {"confirmed_by": "partner"}):
            data = dict({"name": "Camera", "quantity": 1}, **invalid)
            self.admin("mutate", mutation(target, item=data), code=400)
        self.admin("mutate", mutation(target, item={"name": "Camera", "quantity": 1}))
        reopened = Hub(self.hub.home)
        self.addCleanup(reopened.db.close)
        self.mac.hub = reopened
        saved = self.admin()["inventories"][-1]
        self.assertEqual((saved["id"], saved["name"]), (target, "Electronics"))
        camera, = saved["items"]
        self.assertEqual(camera["name"], "Camera")
        removal = mutation(target, "remove", item_id=camera["id"], revision=1)
        self.phone(self.owner, removal, code=403)
        self.admin("mutate", removal)
        self.assertEqual(self.phone(self.owner)["inventories"][-1]["items"], [])

    def test_distinct_credentials_and_listener_boundaries(self):
        creator = self.request(self.mac, "/api/v1/creator/companion", self.mac.key,
                               {"action": "enroll", "label": "Synthetic phone"})["token"]
        for token in (None, self.mac.key, self.mac.client, creator):
            self.phone(token, code=401)
        for token in (None, self.mac.client, self.owner, self.partner):
            self.request(self.mac, inventory.ADMIN + "snapshot", token, code=401)
            self.request(self.mac, inventory.ADMIN + "access", token, {}, code=401)
        self.request(self.device, "/ki-device/v1/creator/projects", self.owner, code=401)
        for route in ("access", "ask", "create", "export"):
            self.request(self.device, inventory.DEVICE + route, self.partner, {}, code=404)
        self.phone(self.partner, Host="other.invalid", code=403)
        self.phone(self.owner, Origin="https://mac.fixture.ts.net", code=403)
        self.admin(Origin="https://other.invalid", code=403)
        for role in ("owner", "partner"):
            self.admin("access", dict(action="enroll", role=role), code=409)
        self.assertNotIn("token", self.admin())
        self.share()
        with patch("ki.inventory.time") as clock:
            clock.time.return_value = 4_000_000_000
            self.phone(self.owner, code=401)
            self.phone(self.partner, code=401)
            self.assertFalse(self.admin()["inventories"][0]["shared"])

    def test_scope_is_revocable_and_replacement_inherits_nothing(self):
        self.assertEqual(self.phone(self.partner)["inventories"], [])
        self.share()
        private = mutation(self.wardrobe, item={"name": "Coat", "quantity": 1})
        self.phone(self.owner, private)
        self.phone(self.partner, private, code=403)
        add = mutation(self.pantry, item={"name": "Tea", "quantity": 1})
        shared = self.phone(self.partner, add)
        self.assertEqual(set(shared), {"format", "role", "inventories"})
        self.assertEqual([row["name"] for row in shared["inventories"]], ["Pantry"])
        self.assertNotIn("Coat", json.dumps(shared))
        self.share(False)
        self.assertEqual(self.phone(self.partner)["inventories"], [])
        self.phone(self.partner, add, code=403)
        self.share()
        self.admin("access", dict(action="revoke", role="partner", device_id=self.partner_id))
        self.phone(self.partner, code=401)
        self.phone(self.partner, add, code=401)
        replacement = self.admin("access", dict(action="enroll", role="partner"))["token"]
        self.assertEqual(self.phone(replacement)["inventories"], [])
        self.share(code=409)
        self.assertEqual(len(self.phone(self.owner)["inventories"]), 2)

    def test_access_rechecked_if_revoked_while_receiving_an_edit(self):
        self.share()

        def receive_body():
            self.admin("access", dict(action="revoke", role="partner", device_id=self.partner_id))
            return mutation(self.pantry, item=dict(name="Milk", quantity=2))

        with self.assertRaises(inventory.Problem) as denied:
            inventory.device_request(self.hub, "Bearer " + self.partner, "POST", "mutate", receive_body)
        self.assertEqual(denied.exception.status, 401)
        self.assertEqual(self.admin()["inventories"][0]["items"], [])

    def test_retry_confirmation_and_concurrent_counts(self):
        self.share()
        add = mutation(self.pantry, item=dict(name="Rice", quantity=0.5, minimum=1, unit="kg"))
        first = self.phone(self.owner, add)
        self.assertEqual(first, self.phone(self.owner, add))
        self.phone(self.owner, dict(add, item=dict(name="Other", quantity=3)), code=409)
        rice, = self.phone(self.partner)["inventories"][0]["items"]
        self.assertEqual(rice["flags"], ["low", "check"])
        confirm = mutation(self.pantry, "confirm", item_id=rice["id"], revision=1)
        self.phone(self.partner, confirm)
        checked = self.phone(self.partner, confirm)["inventories"][0]["items"][0]
        self.assertEqual((checked["revision"], checked["confirmed_by"], checked["flags"]), (2, "partner", ["low"]))
        barrier = threading.Barrier(2, timeout=5)

        def update(token, quantity):
            body = mutation(self.pantry, "edit", item_id=rice["id"], revision=2,
                            item=dict(name="Rice", quantity=quantity, unit="kg", minimum=1))
            barrier.wait()
            return self.phone(token, body, code=None)

        with ThreadPoolExecutor(2) as pool:
            statuses = list(pool.map(update, [self.owner, self.partner], [1, 2]))
        self.assertCountEqual(statuses, [200, 409])
        current = self.admin()["inventories"][0]["items"][0]
        self.assertEqual(current["quantity"], [1, 2][statuses.index(200)])
        self.assertEqual((current["revision"], current["confirmed"], current["flags"]), (3, None, ["check"]))
        self.assertEqual(self.phone(self.partner, confirm)["inventories"][0]["items"], [current])

    def test_inventory_checks_at_cutoffs_without_inference(self):
        today = date(2027, 1, 1)
        now = 1_800_000_000
        item = dict(quantity=1, minimum=1, confirmed=now, expires=None)
        for days, flags in ((-1, ["expired"]), (0, ["soon"]), (7, ["soon"]), (8, [])):
            row = dict(item, expires=(today + timedelta(days=days)).isoformat())
            self.assertEqual(inventory._flags(row, today, now), flags)
        self.assertEqual(inventory._flags(dict(item, quantity=0, minimum=None), today, now), ["low"])
        self.assertEqual(inventory._flags(item, today, now + 30 * 86400 - 1), [])
        self.assertEqual(inventory._flags(item, today, now + 30 * 86400), ["check"])

    def test_review_only_model_reply_and_one_repair_for_bad_edits(self):
        before = self.admin("mutate", mutation(self.pantry, item=dict(name="Rice", quantity=1.5, unit="kg")))
        args = dict(inventory_id=self.pantry, question="Set rice to 2.5 kg")
        self.hub.service = Mock()
        self.hub.service.status.return_value = {"state": "ready"}
        change = dict(row=1, field="quantity", value=2.5)
        self.hub.inventory_infer = infer = Mock(return_value=json.dumps(dict(answer="", suggestions=[change])))
        reply = self.admin("ask", args)
        self.assertTrue(reply["answer"])
        self.assertEqual(reply["suggestions"][0]["value"], 2.5)
        self.assertEqual(infer.call_count, 1)
        invalid = json.dumps(dict(answer="Restock", suggestions=[change, change]))
        advice = dict(answer="Buy another bag.", suggestions=[])
        infer.side_effect = [invalid, json.dumps(advice)]
        reply = self.admin("ask", dict(args, question="What should I restock?"))
        self.assertEqual(reply, advice)
        self.assertEqual(infer.call_count, 3)
        infer.side_effect = [invalid, invalid]
        self.admin("ask", args, code=502)
        self.assertEqual(infer.call_count, 5)
        self.assertEqual(self.admin(), before)

    def test_inference_and_export_are_scoped_and_proposals_require_review(self):
        for target, name in ((self.pantry, "Té"), (self.wardrobe, "Private coat")):
            self.admin("mutate", mutation(target, item=dict(name=name, quantity=1)))
        before = self.admin()
        question = dict(inventory_id=self.pantry, question="Set tea to two")
        self.hub.service = Mock()
        self.hub.inventory_infer = infer = Mock()
        self.hub.service.status.return_value = {"state": "stopped"}
        self.admin("ask", question, code=503)
        infer.assert_not_called()
        self.hub.service.status.return_value = {"state": "ready"}
        change = dict(row=1, field="quantity", value=2)
        infer.return_value = "Invalid JSON"
        self.admin("ask", question, code=502)
        for changes in ([dict(change, row=2)], [dict(change, field="name")], [dict(change, value=-1)],
                        [change, change], [dict(change, inventory_id=self.wardrobe)]):
            infer.return_value = json.dumps(dict(answer="Check tea", suggestions=changes))
            self.admin("ask", question, code=502)
        infer.return_value = json.dumps(dict(answer="Review this count", suggestions=[change]))
        proposal, = self.admin("ask", question)["suggestions"]
        prompt = infer.call_args.args[0][1]["content"]
        self.assertNotIn("Private coat", prompt)
        self.assertEqual(json.loads(prompt)["items"][0]["name"], "Té")
        self.assertEqual(before, self.admin())
        tea = before["inventories"][0]["items"][0]
        self.assertEqual(proposal, dict(item_id=tea["id"], revision=1, field="quantity", value=2))
        approved = mutation(self.pantry, "edit", item_id=proposal["item_id"], revision=proposal["revision"],
                            item=dict(name="Té", quantity=proposal["value"]))
        self.admin("mutate", approved)
        self.assertEqual(self.phone(self.owner)["inventories"][0]["items"][0]["quantity"], 2)
        self.admin("export", {"inventory_id": "missing"}, code=404)
        with ZipFile(BytesIO(self.admin("export", {"inventory_id": self.pantry}))) as package:
            data = package.read("xl/worksheets/sheet1.xml").decode()
        self.assertIn("Té", data)
        self.assertNotIn("Private coat", data)
