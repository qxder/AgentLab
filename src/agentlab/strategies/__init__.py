"""Phase transitions shared by the runtime and model adapters."""

from dataclasses import dataclass, field

from agentlab.contracts import Action, LabError, Plan, StepDone, StrategyName

PHASE_ACTIONS = {
    "direct": {"final", "fail"},
    "tool_calling": {"tool", "final", "fail"},
    "plan": {"plan", "fail"},
    "execute": {"tool", "step_done", "fail"},
    "synthesize": {"final", "fail"},
}
PHASE_INSTRUCTIONS = {
    "direct": "Answer directly. Tools are unavailable.",
    "tool_calling": "Use tools if useful and answer when ready. Recover from tool errors if possible.",
    "plan": "Create a short executable plan. Put each planned operation in its own step.",
    "execute": "Work only on the current plan step (zero-based index). Use tools if useful, "
               "then emit step_done with the result of this step.",
    "synthesize": "Use completed steps and observations to produce the final answer.",
}


@dataclass
class Strategy:
    name: StrategyName
    phase: str = field(init=False)
    plan: list[str] = field(default_factory=list)
    step: int = 0

    def __post_init__(self):
        self.phase = {"direct": "direct", "tool-calling": "tool_calling",
                      "plan-execute": "plan"}[self.name]

    def accept(self, action: Action) -> None:
        if action.kind not in PHASE_ACTIONS[self.phase]:
            raise LabError("invalid_action", f"Action is unavailable in phase {self.phase}")
        if isinstance(action, Plan):
            self.plan = action.steps
            self.phase = "execute"
        elif isinstance(action, StepDone):
            self.step += 1
            if self.step == len(self.plan):
                self.phase = "synthesize"

    @property
    def uses_tools(self) -> bool:
        return self.phase in {"tool_calling", "plan", "execute"}
