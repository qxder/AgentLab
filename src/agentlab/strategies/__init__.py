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
    "direct": "Answer directly from the task. Tools are unavailable. If required data is missing, emit fail.",
    "tool_calling": "Use the available tools for operations they support. Use calculator for arithmetic "
                    "and the appropriate lookup for fixture data. For a lookup followed by arithmetic, first "
                    "look up the value, then call calculator with the observed value. Finalize only when "
                    "all requested operations are complete. Recover from tool errors if possible.",
    "plan": "Write a short plan with one operation per step. Separate retrieving data from computing with it. "
            "Emit plan now. Tool calls are allowed in execute.",
    "execute": "Work on current_plan_step only. If it needs a tool, emit tool for that operation. "
               "If this step already has a successful result, emit step_done with that result now. "
               "Do not perform a later step. A step_done advances the plan. Final is only allowed in synthesize.",
    "synthesize": "Use completed steps and observations to return the requested final answer.",
}
ACTION_REPAIR = {
    "invalid_action": "The previous action kind is illegal here. Choose one of the listed kinds.",
    "invalid_model_json": "The previous output could not be parsed. Emit only one JSON object, without a code fence.",
    "invalid_model_output": "The previous object failed validation. Match one of the listed shapes exactly.",
    "model_output_truncated": "The previous response hit the output limit. Use shorter field values.",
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
