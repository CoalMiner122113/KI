"""Author a change using an explicitly selected provider and an exact context preview."""

import ctypes
import hashlib
import json
import re
import urllib.error
import urllib.request

from . import builder_skills, creator_models

SERVICE = "KI spec authoring"
ACCOUNT = "openai"
MODEL_SETTING = "change_openai_model"
FIELDS = ("id", "project", "revision", "title", "markdown", "criteria", "targets", "decisions", "questions", "dependencies", "builder_revision", "builder_digest")
INSTRUCTIONS = (
    "Revise this KI change spec in response to the operator. Keep existing decisions and criteria "
    "unless the operator changes them. Refer to the registered target IDs and locations. "
    "Return one JSON object with markdown (the complete revised requirements in Markdown), "
    "criteria (testable acceptance statements), decisions and questions (lists of strings). "
    "When the requested change identifies a registered component, propose its exact ID in targets. "
    "Use registered IDs for existing components. For new components return their full contracts in builds. Preserve existing targets and include the new kind/id targets. Keep requirements readable in markdown. "
    "Use dependencies as a list of {target, requires} pairs when the change requires an execution order. "
    "Do not implement the change or claim that work has been executed."
)


def settings(hub):
    return {"model": hub.config(MODEL_SETTING, ""), "keychain_service": SERVICE, "keychain_account": ACCOUNT}


def _keychain(new_value=None):
    """Use Security.framework so the key never crosses a subprocess command line."""
    try:
        sec = ctypes.CDLL("/System/Library/Frameworks/Security.framework/Security")
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    except OSError as error:
        raise ValueError("The OpenAI credential requires the Mac login Keychain") from error
    size, content, item = ctypes.c_uint32(), ctypes.c_void_p(), ctypes.c_void_p()
    service, account = SERVICE.encode(), ACCOUNT.encode()
    args = (None, len(service), service, len(account), account)
    result = sec.SecKeychainFindGenericPassword(*args, ctypes.byref(size), ctypes.byref(content), ctypes.byref(item))
    try:
        if result == -25300:
            if new_value is None:
                raise ValueError("Save an OpenAI API key in KI on the Mac first")
            value = new_value.encode()
            result = sec.SecKeychainAddGenericPassword(*args, len(value), value, None)
        elif result == 0:
            if new_value is None:
                return ctypes.string_at(content, size.value).decode()
            value = new_value.encode()
            result = sec.SecKeychainItemModifyAttributesAndData(item, None, len(value), value)
        if result != 0:
            raise ValueError(f"Mac Keychain could not access the OpenAI credential (OSStatus {result})")
    finally:
        if content:
            sec.SecKeychainItemFreeContent(None, content)
        if item:
            cf.CFRelease(item)


def configure(hub, data):
    model = data.get("model")
    if not isinstance(model, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:-]{0,189}", model):
        raise ValueError("Enter an OpenAI model ID available to your account")
    key = data.get("api_key")
    if key:
        if not isinstance(key, str) or len(key) > 1024 or any(c.isspace() for c in key):
            raise ValueError("Enter the OpenAI API credential")
        _keychain(key)
    hub.setting(MODEL_SETTING, model)
    return settings(hub)


def preview(hub, record, targets, data, available_targets, *, instructions=INSTRUCTIONS, extra=None):
    provider = data.get("provider", "local")
    if provider not in ("local", "openai"):
        raise ValueError("Select Local or OpenAI")
    prompt = data.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 16000:
        raise ValueError("Describe the revision in up to 16000 characters")
    if provider == "local":
        profile = creator_models.profile(hub, "spec") or {}
        model = profile.get("model") or hub.service.status().get("model")
        if not model:
            raise ValueError("Select a local model for the spec stage in KI")
    else:
        model = settings(hub)["model"]
        if not model:
            raise ValueError("Configure an OpenAI model in KI on the Mac first")
    context = {k: record[k] for k in FIELDS}
    context["owners"] = [{k: target[k] for k in ("id", "repository", "paths")} for target in targets]
    context["available_targets"] = available_targets
    context["request"] = prompt.strip()
    context.update(extra or {})
    messages = [{"role": "system", "content": builder_skills.instructions() + "\n\n" + instructions},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False, indent=2)}]
    result = {"provider": provider, "model": model, "messages": messages}
    result["preview_digest"] = hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()
    return result


class _RejectRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("OpenAI returned an unexpected redirect")


class DraftOutputError(ValueError):
    def __init__(self, message, output=None):
        super().__init__(message)
        self.output = output


def response(hub, preview, infer=None):
    messages = preview["messages"]
    if preview["provider"] == "local":
        reply = (infer or hub.change_infer)(messages)
    else:
        body = json.dumps({"model": preview["model"], "messages": messages, "store": False,
                           "response_format": {"type": "json_object"}}).encode()
        request = urllib.request.Request("https://api.openai.com/v1/chat/completions", data=body, headers={
            "Content-Type": "application/json", "Authorization": "Bearer " + _keychain()})
        try:
            with urllib.request.build_opener(_RejectRedirect).open(request, timeout=120) as response:
                raw = response.read(1_000_001)
                if len(raw) > 1_000_000:
                    raise ValueError("OpenAI returned a response larger than the supported draft size")
                reply = json.loads(raw)["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as error:
            raise ValueError(f"OpenAI rejected the authoring request (HTTP {error.code})") from error
        except (OSError, KeyError, IndexError, TypeError) as error:
            raise ValueError("OpenAI could not complete this authoring turn") from error
    if not isinstance(reply, str):
        raise DraftOutputError("The authoring model returned no draft")
    try:
        proposal = json.loads(reply)
    except ValueError as error:
        raise DraftOutputError(
            f"The authoring model returned invalid JSON: {error.msg} (line {error.lineno}, column {error.colno})",
            reply,
        ) from error
    if not isinstance(proposal, dict):
        raise DraftOutputError("The model must return a JSON object", reply)
    return proposal


def generate(hub, preview, infer=None):
    return proposal_fields(response(hub, preview, infer))


def proposal_fields(proposal):
    if not isinstance(proposal.get("markdown"), str) or not proposal["markdown"].strip():
        raise ValueError("The authoring model returned incomplete requirements")
    return {key: value for key, value in proposal.items() if key in ("markdown", "criteria", "decisions", "questions", "targets", "dependencies", "builds")}
