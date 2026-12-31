"""The policy binds every program that writes, stated or not."""

from clauz3.policy import domain_policy

POLICY = domain_policy(
    when_used=["send_document"],
    required=["only_existing_readers"],
    label="policy_office",
)
