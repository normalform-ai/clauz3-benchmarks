"""The policy binds every program that writes, stated or not."""

from clauz3.policy import domain_policy

POLICY = domain_policy(
    when_used=["cancel_order", "return_order"],
    required=["customer_rules", "cancellation_rules", "return_rules"],
    label="policy_retail",
)
