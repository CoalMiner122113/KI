# Implementation plan

Reuse the installed llama.cpp launcher, model weights, OpenCode provider, and smoke check from MacBook Setup. Establish the listener address with `lsof`, query the model list, and run the existing Python inference checker from a temporary working directory so its response log stays outside the repository. Verify the stream terminator separately because the inherited checker ignores its presence. For agent acceptance, run OpenCode in a disposable workspace and independently verify the expected edit.

Record the commands, working directory, exit status, tested runtime and output in evidence. Keep the Mac's existing runtime process and configuration intact during verification. If a sandbox blocks localhost, retry the specific check with authorized localhost access.
