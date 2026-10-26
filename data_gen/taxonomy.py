"""Single source of truth for labels; part of the data-gen → model contract (SPEC-data-gen.md)."""

LABELS = ("scam", "normal")

# Order matters: the index is the hook-head class id, and "none" must be class 0.
HOOKS = (
    "none",
    "authority_impersonation",
    "urgency",
    "fear_of_loss",
    "credential_request",
    "money_transfer",
    "secrecy",
    "reward_lure",
)

SCAM_PATTERNS = (
    "fake_police",
    "fake_bank",
    "fake_delivery_fee",
    "prize_lottery",
    "relative_emergency",
    "fake_telco",
    "investment_job",
)

NORMAL_PATTERNS = (
    "bank_reminder",
    "delivery",
    "family",
    "customer_service",
    "friend_chat",
    "work_call",
)

# Normal calls that sound like scams; ≥ 30% of normal scripts must use these.
HARD_NEGATIVE_PATTERNS = ("bank_reminder", "delivery", "family", "customer_service")
