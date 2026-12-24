"""Validated data exchanged by the KI Learning workspace and companion."""

import hashlib
import json

FORMAT = 1
REFERENCES = [
    {"title": "llama.cpp", "url": "https://github.com/ggml-org/llama.cpp",
     "note": "A local inference runtime with GGUF model files, multiple backends, and weight quantization support. Runtime memory also includes context-dependent state and workspace overhead."},
    {"title": "Language Models are Few-Shot Learners", "url": "https://arxiv.org/abs/2005.14165",
     "note": "An example of autoregressive language model pretraining. In-context examples are passed as input during evaluation without gradient updates."},
    {"title": "Training language models to follow instructions with human feedback", "url": "https://arxiv.org/abs/2203.02155",
     "note": "InstructGPT uses demonstrations for supervised fine-tuning and ranked model outputs for preference learning followed by reinforcement learning."},
    {"title": "Direct Preference Optimization", "url": "https://arxiv.org/abs/2305.18290",
     "note": "DPO uses preferred and rejected completions to optimize a policy directly with a preference objective and a reference policy."},
    {"title": "llama.cpp quantization measurements", "url": "https://github.com/ggml-org/llama.cpp/blob/master/tools/quantize/README.md",
     "note": "For an ideal dense tensor, multiply the parameter count by bits per weight and divide by eight to estimate bytes. "
             "For example, 13 billion weights at 8 bits have a 13 GB decimal payload, while 16 bits gives 26 GB. "
             "Actual GGUF sizes include scales, other tensor types and metadata. Total runtime memory also includes KV cache and workspace."},
]
SEED = ("I know the basics of AI and want to understand local inference runtimes, "
        "pretraining and post-training in more depth.")
SEED_OUTLINE = [
    "Trace tokens through prompt processing and decoding.",
    "Compare the roles of quantized weights and context-dependent cache in local runtime memory.",
    "Trace data preparation and next-token prediction in pretraining.",
    "Explain held-out evaluation and detect data leakage in a small example.",
    "Explain how supervised fine-tuning uses examples of desired responses.",
    "Compare RLHF and DPO using a worked pair of preferred and rejected responses.",
    "Choose a diagnostic for a simple latency, memory, or instruction-following scenario.",
]


def dump(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def object_fields(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields.split()):
        raise ValueError("Expected object fields: " + fields)
    return value


def string(value, limit=400, *, empty=False):
    if not isinstance(value, str) or len(value) > limit or (not empty and not value.strip()):
        raise ValueError(f"Expected text within {limit} characters")
    return value.strip()


def array(value, minimum, maximum, convert):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise ValueError(f"Expected {minimum} to {maximum} entries")
    return [convert(item) for item in value]


def integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"Expected an integer from {minimum} to {maximum}")
    return value


def visual_value(value):
    if type(value) not in (int, float) or not 0 <= value <= 10**12:
        raise ValueError("Expected a nonnegative numeric comparison value under one trillion")
    return value


def plan(value):
    object_fields(value, "title modules")
    modules = array(value["modules"], 3, 8, lambda item: {
        "title": string(object_fields(item, "title objective prerequisite minutes")["title"], 120),
        "objective": string(item["objective"]),
        "prerequisite": string(item["prerequisite"], empty=True),
        "minutes": integer(item["minutes"], 10, 15),
    })
    if len({item["title"].casefold() for item in modules}) != len(modules):
        raise ValueError("Use a distinct title for each module")
    return {"title": string(value["title"], 120), "modules": modules}


def visual(raw):
    if raw is None:
        return None
    object_fields(raw, "kind title intro entries")
    kind = raw["kind"]
    fields = {"steps": "label detail", "compare": "label detail value", "match": "label detail"}
    if kind not in fields:
        raise ValueError("Unknown visual type")
    entries = []
    for item in array(raw["entries"], 2, 6, lambda item: object_fields(item, fields[kind])):
        entry = {"label": string(item["label"], 160), "detail": string(item["detail"], 500)}
        if kind == "compare":
            entry["value"] = visual_value(item["value"])
        entries.append(entry)
    if len({item["label"] for item in entries}) != len(entries):
        raise ValueError("Visual labels must be distinct")
    if kind == "match" and len({item["detail"] for item in entries}) != len(entries):
        raise ValueError("Match options must be distinct")
    return {"kind": kind, "title": string(raw["title"], 120),
            "intro": string(raw["intro"], 600), "entries": entries}


def module(value, references):
    object_fields(value, "sections visual cards quiz sources")
    sections = array(value["sections"], 2, 6, lambda item: {
        "title": string(object_fields(item, "title text")["title"], 120),
        "text": string(item["text"], 3500),
    })
    cards = array(value["cards"], 2, 8, lambda item: {
        "front": string(object_fields(item, "front back")["front"]),
        "back": string(item["back"], 800),
    })

    def question(item):
        object_fields(item, "prompt choices correct explanation section")
        choices = array(item["choices"], 2, 5, lambda choice: string(choice, 240))
        if len(set(choices)) != len(choices):
            raise ValueError("Quiz choices must be distinct")
        return {"prompt": string(item["prompt"], 500), "choices": choices,
                "correct": integer(item["correct"], 0, len(choices) - 1),
                "explanation": string(item["explanation"], 1000),
                "section": integer(item["section"], 0, len(sections) - 1)}

    quiz = array(value["quiz"], 2, 8, question)
    if len({item["prompt"].casefold() for item in quiz}) != len(quiz):
        raise ValueError("Quiz prompts must be distinct")
    if len({item["front"].casefold() for item in cards}) != len(cards):
        raise ValueError("Card prompts must be distinct")
    source_ids = array(value["sources"], 0, len(references),
                       lambda i: integer(i, 0, len(references) - 1))
    return {"sections": sections, "visual": visual(value["visual"]), "cards": cards,
            "quiz": quiz, "sources": [references[i] for i in dict.fromkeys(source_ids)]}


def version(candidate, descriptor, course, index, revision, correction=None):
    def identified(kind, item):
        identity = hashlib.sha256(dump(item).encode()).hexdigest()[:24]
        return dict(item, id=f"{kind}-{identity}")

    # Quiz identity depends on the question and its answer, independent of where its explanation links.
    quiz = []
    for question in candidate["quiz"]:
        item = identified("quiz", {k: v for k, v in question.items() if k != "section"})
        quiz.append(dict(item, section=question["section"]))
    return {
        **descriptor, **candidate, "format": FORMAT, "course": course, "module": index,
        "revision": revision, "correction": correction,
        "cards": [identified("card", item) for item in candidate["cards"]], "quiz": quiz,
    }
