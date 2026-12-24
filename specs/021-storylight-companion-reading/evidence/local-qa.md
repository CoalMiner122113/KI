# Storylight Companion local verification

Verified 2026-11-24 with synthetic Storylight books. The KI/iPhone checkout was based on `275ec691bbe35b45346f0e8e2322747c4e8ad977` and the Mac studio checkout on `610c6ada7981a8662f2115a93eea6e5fda395f5f`. Verification used the working trees, including the existing Mac chapter reflow changes. The iPhone source and QA diff SHA-256 was `6833ece65474c544464bb2b118ba1f0f0efcddc4101fb649b8cbb3695133207f`. The diff SHA-256 over the eight edited Mac files was `d3663cda19dd1e165583e8a79ed34136de17119df23573d272e2709aa87c9537`.

## Mac studio

- `python3 -B -m unittest discover -s audiobook-studio` passed all 87 tests using Python 3.12 with Pillow and pypdf. Coverage includes standalone character and equipment attachments, later-volume and unrelated-book rejection, collection pins and reordering, image cutoff and removal, existing scene pins, stable feedback targets, and recap cache fallback.
- `node --check` passed for `world.js`, `library-ui.js`, and `project.js`. All five `test_world_visibility.cjs` tests passed.
- WebKit opened a disposable local Storylight book, assigned a book-owned equipment image through World building, reopened its reveal information, verified the exported snapshot contained the assignment description, and removed the assignment.

## iPhone companion

- Generated v1 fixture snapshots using `test_companion.py --fixtures`. Compiled and ran `QA/SnapshotChecks.swift` with `Snapshot.swift` and `Library.swift`. It verified spoiler-scoped reference images, independent collection volume imports and removal, exact shared asset identity, recap availability, legacy state, snapshot refresh, and feedback persistence.
- The shared scheme built for iOS and iOS Simulator without signing. The simulator displayed the synthetic snapshot import confirmation with two chapters and one recap.
- A temporary XCUITest target passed on the iPhone 17 Pro simulator running iOS 27.2. It verified the character photo filter, image accessibility labels and equipment photo indicator changes on spoiler reveal and rollback, image expansion on Hide text, Hide image and Show image, Summary selection and fallback in an image-free chapter, and returning from a World source link with the preferred reading mode preserved.

## Physical device and release

The paired physical iPhone was unavailable during the initial verification. AirDrop, physical-device VoiceOver and largest accessibility text sizes remain open. The live Mac service still requires the normal release pairing and deployment workflow.

### Development install

- Xcode 27.2 (27B52) built Storylight Companion 0.3.0 (3) with the existing Apple Development signing identity and `local.ki.storylight-companion` bundle ID. Signature verification passed. The installed build used the KI base above with the iPhone source, QA and project diff SHA-256 `782c48f8647932bf5add64b681bb7c0c33e0961b999bbb2fce5bc7e4e34cd63d`.
- Installed over 0.2.0 (2) on the connected iPhone 15 Pro running iOS 27.3. A device app query confirmed 0.3.0 (3) under the same bundle ID. The first launch attempt was denied while the device was locked.
