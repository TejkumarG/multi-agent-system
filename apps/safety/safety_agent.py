"""
SafetyAgent - Evaluates risk of actions and decides HITL requirements.
"""
from common.logging import get_logger
from common.models import Task, HITLAction
from apps.safety.risk_rules import RISK_RULES, HITL_THRESHOLD
from apps.executor.tools import get_risk_score

log = get_logger("safety")


class SafetyAgent:
    """Evaluates task risk and determines if human approval needed."""

    def __init__(self):
        self.rules = RISK_RULES
        self.threshold = HITL_THRESHOLD

    def check(self, task: Task) -> tuple[str, float, HITLAction | None]:
        """
        Evaluate task risk.

        Returns:
            tuple: (decision, risk_score, hitl_action or None)
            decision is "approve" or "require_hitl"
        """
        score = self._compute_risk(task)
        task.risk_score = score

        if score >= self.threshold:
            hitl_action = HITLAction(
                task_id=task.id,
                action=task.action,
                risk_score=score,
            )
            log.info("risk_high_hitl_required",
                     task_id=task.id,
                     action=task.action,
                     risk_score=score,
                     threshold=self.threshold)
            return "require_hitl", score, hitl_action

        log.info("risk_low_approved",
                 task_id=task.id,
                 action=task.action,
                 risk_score=score)
        return "approve", score, None

    def _compute_risk(self, task: Task) -> float:
        """Compute risk score based on tool registry and rules."""
        action = task.action.lower()
        params = str(task.params).lower()

        # First check tool registry (dynamic, no hardcoding)
        tool_risk = get_risk_score(action)
        if tool_risk > 0.5:  # If tool registry has specific risk
            return tool_risk

        max_score = tool_risk  # Start with tool registry score

        # Then apply pattern-based rules for additional keywords
        for category, pattern, score in self.rules:
            pattern_lower = pattern.lower()

            # Check if pattern matches action or params
            if pattern_lower == "*":
                if category in action:
                    max_score = max(max_score, score)
            elif pattern_lower in action or pattern_lower in params:
                max_score = max(max_score, score)

        return max_score


# Singleton
safety_agent = SafetyAgent()
