# KI Learning Companion

The Mac workspace lives at **KI Services → KI Learning**. From a source checkout, run the KI server and open `/learning/` on its loopback address. Start or reuse an eligible model through KI, then enter a topic or start with the AI course prompt.

## Build and connect

Open `LearningCompanion.xcodeproj` and choose the **LearningCompanion** scheme. The bundle ID is `local.ki.learning-companion`, the minimum target is iOS 17, and the course package format is 1. The project uses your Xcode development team for device signing. The [KI catalogue delivery procedure](../../specs/015-ios-app-catalogue/device-delivery.md) covers signing, install, and receipts.

1. Prepare a trusted HTTPS endpoint on your private network. Forward only `/learning-device/v1/` to the standalone Learning listener at `127.0.0.1:18768`, preserving the private request hostname and full path. The other KI endpoints remain local.
2. In KI Learning on the Mac, open **iPhone setup**, save the endpoint hostname, and create an enrollment token. The token is shown once and expires after 90 days. Revoke it here when replacing or retiring an enrollment.
3. On iPhone, open **Setup**, enter the HTTPS address and token, and connect. Open a course and download one module or the available course. The simulator also supports a loopback HTTP fixture for local testing.
4. Open **Downloaded modules** while offline. The phone saves study activity locally and synchronizes it in the foreground when the Mac is reachable. **Sync with Mac** retries on demand. Corrected packages appear in the course library as separate downloads.

See the [learning contract](../../specs/023-learning-workspace/contract.md) for package and sync behavior and the [acceptance evidence](../../specs/023-learning-workspace/evidence/local-qa.md) for the tested configuration.
