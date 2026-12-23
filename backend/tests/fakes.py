from app.ai.provider import AIUnavailable, AssistantTurn, ToolCall


class ScriptedProvider:
    """Returns pre-written turns in order and records what it was sent."""

    def __init__(self, *turns: AssistantTurn | Exception):
        self.turns = list(turns)
        self.calls: list[list[dict]] = []

    def complete(self, messages, tools):
        self.calls.append(messages)
        if not self.turns:
            return AssistantTurn(text="(no more scripted turns)")
        t = self.turns.pop(0)
        if isinstance(t, Exception):
            raise t
        return t


def tool(name: str, call_id: str = "call_1", **args) -> AssistantTurn:
    import json

    return AssistantTurn(text="", tool_calls=[ToolCall(id=call_id, name=name, arguments=args,
                                                         raw_arguments=json.dumps(args))])


def say(text: str) -> AssistantTurn:
    return AssistantTurn(text=text)


DOWN = AIUnavailable("down")
