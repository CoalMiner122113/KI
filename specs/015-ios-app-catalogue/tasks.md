# KI iOS App Catalogue tasks

The catalogue workflow is implemented in the checkout. The physical fixture install and update are pending. See [local QA](evidence/local-qa.md).

| Order | Task | Acceptance |
| --- | --- | --- |
| 1 | Review and approve the catalogue contract. Add the client artifact and version record to Creator with compatibility checks for existing projects. | IOS-CAT-03 |
| Early device check | Build a small native fixture, pair a physical iPhone, sign it in Xcode, run it, then verify an in-place update preserves fixture data. Record the results before relying on the install path for Storylight. This can run before the Creator UI exists. | IOS-CAT-05 |
| 2 | Add the iOS Apps list and detail and seed the Storylight Companion draft. Verify links and repeatable adoption. | IOS-CAT-01 |
| 3 | Register checked build receipts, publish fixture releases and link exact dependency pins into project checkpoints. Exercise failed and incomplete receipts. | IOS-CAT-02, IOS-CAT-03, IOS-CAT-04 |
| 4 | Reopen the catalogue and both release versions against the isolated store, run Creator regressions, and record implementation evidence and review, including the physical-device check. | IOS-CAT-01 through IOS-CAT-05 |
