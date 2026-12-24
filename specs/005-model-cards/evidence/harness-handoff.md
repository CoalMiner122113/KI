# Inference profile handoff · December 11, 2026

Working directory was the KI platform checkout at base revision `275ec69`, including the operator’s existing working tree edits. Browser and CLI checks used a disposable KI home, a synthetic model and a temporary project.

| Criterion | Verification | Result |
| --- | --- | --- |
| MC-05 | `python3 -m unittest discover -s tests -p test_inference_profiles.py` | Passed validation, profile isolation, retry and stale-write checks. |
| MC-05 | WebKit through the KI operator routes | Opened the inference landing page, selected LM Studio, changed model, context, output, key reference and temperature, saved the profile and reopened it. Checked the OpenCode export, cURL bearer reference and generic request. An invalid budget disabled export. |
| MC-05 | `opencode models ki-profile` with the browser-generated configuration | OpenCode 1.19.6 listed the configured model. The check validated configuration loading offline. |
