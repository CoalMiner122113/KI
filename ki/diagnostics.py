"""Structured failure evidence shared by the KI worker and Creator."""

DETAILS = {
    "model-request": ("Builder inference", "The model request failed before a candidate was returned.",
                      "Check the local inference service and retry the build."),
    "model-output": ("Builder response", "The builder could not read the model’s response as a candidate.",
                     "Retry code generation and check that the response is one complete JSON object."),
    "generated-python": ("Generated Python", "The candidate contains invalid Python syntax.",
                         "Check the indicated line in the generated source or regenerate the candidate."),
    "candidate-shape": ("Candidate validation", "The generated candidate does not meet the builder contract.",
                        "Check the run entry point and compare the candidate with the approved schemas."),
    "tool-launch": ("Sandbox launch", "KI could not start the tool process.",
                    "Check that the local Python runtime and macOS sandbox launcher are available."),
    "tool-load": ("Tool loading", "The tool failed while loading its source.",
                  "Check the indicated line and confirm the tool uses available modules."),
    "tool-runtime": ("Tool execution", "The tool raised an exception while running.",
                     "Check the indicated source line and reproduce with the approved synthetic input."),
    "output-contract": ("Output validation", "The tool’s result did not match its output contract.",
                        "Compare the result shape with the approved output schema."),
    "fixture-mismatch": ("Example check", "The tool’s result differed from the approved example.",
                         "Compare the actual result and expected output before retrying the example."),
    "runner-exit": ("Tool process", "The tool process exited without an output or a reported exception.",
                    "Check the exit status and retry with a synthetic input."),
    "runner-protocol": ("Tool output", "The tool sent unreadable output to the runner.",
                       "Return a JSON-compatible result from run(data) without printing to standard output."),
    "runner-output-limit": ("Tool output", "The tool output exceeded the 1 MiB runner limit.",
                            "Return a smaller result or split the request into smaller inputs."),
    "runner-timeout": ("Tool execution", "The tool timed out.",
                      "Check whether the tool is waiting for inference, a dependency, or an unfinished operation."),
    "sensitive-failure": ("Sensitive run", "The sensitive run failed.",
                          "Use synthetic data to reproduce the failure and capture more detail."),
    "legacy-run": ("Recorded run", "This earlier run has only the original error message.",
                   "A fresh run can capture the failing phase and other diagnostic details."),
    "build-preflight": ("Build preflight", "Creator could not start the approved build.",
                        "Check the error against the saved build contract and approval."),
    "service-check": ("Service lifecycle checks", "The service candidate failed its isolated checks.",
                      "Review the recorded port, readiness, shutdown, and restart evidence."),
    "implementation-check": ("Implementation checks", "Creator stopped while checking the candidate.",
                             "Review the reported error, the source in the owning checkout, and the approved example."),
    "context-unavailable": ("Context admission", "KI could not read the active context limit.",
                            "Start the selected model and check its runtime status."),
    "context-limit": ("Context admission", "The rendered prompt and reserved output exceed the active context window.",
                      "Reduce the approved packet or choose a validated larger window."),
    "generation-length": ("Builder response", "Generation reached its output budget.",
                          "Retry a smaller implementation unit within the approved scope."),
    "host-integration": ("Runtime capability", "The source requests host automation from a sandboxed tool.",
                         "Use an offline fixture for the check and a separately approved integration for live operations."),
}


def details(code, **fields):
    stage, summary, next_step = DETAILS[code]
    result = {"code": code, "stage": stage, "summary": summary, "next_step": next_step}
    for key in ("line", "column", "exit_status"):
        if type(fields.get(key)) is int:
            result[key] = fields[key]
    exception = fields.get("exception")
    if isinstance(exception, str) and exception in {"SyntaxError", "IndentationError", "TabError", "JSONDecodeError",
                     "ValueError", "TypeError", "KeyError", "RuntimeError", "PermissionError",
                     "ImportError", "ModuleNotFoundError", "AttributeError", "NameError",
                     "OSError", "FileNotFoundError", "StopIteration"}:
        result["exception"] = exception
    return result


class RunFailure(ValueError):
    def __init__(self, code, **fields):
        self.diagnostic = details(code, **fields)
        super().__init__(self.diagnostic["summary"])


def runner_failure(tool, report):
    builder = tool in ("tool-builder", "service-builder") and report.get("phase") == "run"
    cause = report.get("cause")
    syntax = ("SyntaxError", "IndentationError", "TabError")
    if builder and (cause in syntax or report.get("exception") in syntax):
        code = "generated-python"
    elif builder and (cause == "JSONDecodeError" or report.get("exception") == "JSONDecodeError"):
        code = "model-output"
    elif builder and report.get("candidate_shape") is True:
        code = "candidate-shape"
    elif report.get("phase") in ("compile", "load"):
        code = "tool-load"
    elif report.get("phase") == "encode":
        code = "output-contract"
    else:
        code = "tool-runtime"
    return RunFailure(code, line=report.get("line"), column=report.get("column"),
                      exception=cause or report.get("exception"))
