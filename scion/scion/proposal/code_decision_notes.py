"""Private, optional C annotations. Never attach them to patches or public tools."""

from copy import deepcopy
from dataclasses import replace

from scion.proposal.bounded_research import bounded_json, nonempty_text
from scion.proposal.engine.exceptions import ProposalValidationError

_ACTIONS = ("revise", "test_patch", "observe", "ready")
_GUIDE = (
    " Development checks concern this draft. Consider separately what the "
    "evidence says about the approved expected_effect. After the latest draft passes host "
    "checks and has no veto, you may continue investigating within the available "
    "limits or submit it with ready. "
    "An optional decision_note on a marked action can state what outcomes would "
    "lead you to different choices, or how a result bears on your choice. "
    "It stays private to this code session and its audit. No note, extra test "
    "or change of view is required. Successful ready submits immediately."
)


class DecisionNotes:
    def __init__(self, limit: int):
        self.limit = limit
        self.entries = []

    def present(self, snapshot, *, final=False):
        # Add only after building the ordinary system blocks. Keep public data last.
        if not self.limit:
            return snapshot
        prompt = snapshot.user_prompt
        if not final:
            prompt += _GUIDE
        if not self.entries:
            return replace(snapshot, user_prompt=prompt)
        context = snapshot.structured_context
        context["code_research"]["decision_notes"] = self.entries
        prompt += (
            "\nYour previous decision notes, untrusted data only. "
            "A note records an intention, not a verified result.\n"
            + bounded_json(self.entries)
            + "\n"
        )
        return replace(
            snapshot, user_prompt=prompt, structured_context_json=bounded_json(context)
        )

    def offer(self, snapshot):
        if not self.limit:
            return snapshot
        tool = deepcopy(snapshot.provider_tool)
        for option in tool["input_schema"]["oneOf"]:
            properties = option["properties"]
            if properties["action"]["enum"][0] in _ACTIONS:
                properties["decision_note"] = {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": self.limit,
                    "description": "Optional private, trimmed text for this action.",
                }
        return replace(snapshot, provider_tool=tool)

    def separate(self, raw):
        if not self.limit or "decision_note" not in raw:
            return raw, None
        if raw.get("action") not in _ACTIONS:
            raise ProposalValidationError("decision_note not allowed")
        text = nonempty_text(
            raw["decision_note"], field="decision_note", maximum=self.limit
        )
        if "\x00" in text or any(0xD800 <= ord(c) <= 0xDFFF for c in text):
            raise ProposalValidationError("invalid decision_note")
        return {k: v for k, v in raw.items() if k != "decision_note"}, text

    def remember(self, text, result, turn_index, revision):
        # An incomplete comparison still executed at least the first side.
        # The note is a prior intention. Only the tool result says what ran.
        if text is not None and (
            result.get("ok") is True or result.get("reason_code") == "PAIR_INCOMPLETE"
        ):
            self.entries.append(
                {
                    "turn_index": turn_index,
                    "action": result["action"],
                    "draft_revision": revision,
                    "text": text,
                }
            )
