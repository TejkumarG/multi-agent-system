"""
Risk rules for action evaluation.
Format: (tool_category, action_pattern, risk_score)
"""

RISK_RULES = [
    # Database operations
    ("db", "DELETE", 0.9),
    ("db", "DROP", 1.0),
    ("db", "TRUNCATE", 1.0),
    ("db", "UPDATE", 0.7),
    ("db", "INSERT", 0.3),
    ("db", "SELECT", 0.1),

    # GitHub operations
    ("github", "force_push", 0.95),
    ("github", "delete_branch", 0.8),
    ("github", "merge", 0.6),
    ("github", "push", 0.4),
    ("github", "pull", 0.1),

    # Shell operations
    ("shell", "rm", 0.9),
    ("shell", "sudo", 1.0),
    ("shell", "*", 0.8),

    # File operations
    ("file", "delete", 0.8),
    ("file", "write", 0.5),
    ("file", "read", 0.1),

    # API operations
    ("api", "POST", 0.4),
    ("api", "DELETE", 0.7),
    ("api", "PUT", 0.5),
    ("api", "GET", 0.1),
]

# Threshold for requiring human approval
HITL_THRESHOLD = 0.8
