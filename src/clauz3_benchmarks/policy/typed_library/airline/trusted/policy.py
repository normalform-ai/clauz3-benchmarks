"""The policy binds every program that writes, stated or not."""

from clauz3.policy import domain_policy

POLICY = domain_policy(
    when_used=["cancel_reservation"],
    required=["customer_rules", "cancellation_rules"],
    label="policy_airline",
)
