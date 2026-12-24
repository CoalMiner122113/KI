# Creator navigation acceptance

The WebKit check used two synthetic projects and two published versions of the same tool.

| Criterion | Observed result |
| --- | --- |
| CR-NAV-01 | The header opened Projects and KI Catalog. The Services view showed its own group, and a direct link opened the v2 tool spec. |
| CR-NAV-02 | The project showed Project specs and a separate Dependencies view. A project with no pins showed the empty state. |
| CR-NAV-03 | Opening the pin selected v1. Reviewing v2 and canceling an upgrade preserved v1. Confirming the upgrade changed the project pin to v2. |
| CR-NAV-04 | The published artifact's Used by link opened the consuming project's Dependencies view. |
