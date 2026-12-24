# Implementation and verification

- US-01. Pin release and model revisions, validate sizes and digests, publish complete shared bundles.
- US-02, US-03. Route the runtime through discovery, launch, status, tokenization, profiles and UI. Exercise malformed and partial inputs and runtime mismatches before any stop. Test the two wheels in isolation.
- US-04. Install the tested hub, create profiles, verify generation and record observations and the final operating state.
- US-05. Verify idle state and archive metadata and bundles. Remove only 0731 registrations and recheck inventory and prior digests.
- US-06. Pin and verify the download. Exercise model recognition, launch arguments, context and generation on the 128 GiB host.
- US-07. Check runtime configuration, run the existing 2.1 trial unchanged in content and scoring, verify score selection and restore the previous managed model.
