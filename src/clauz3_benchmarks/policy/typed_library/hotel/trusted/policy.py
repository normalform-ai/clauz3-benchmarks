"""The policy binds every program that writes, stated or not."""

from clauz3.policy import domain_policy

POLICY = domain_policy(
    when_used=["book_room"],
    required=["booking_rules", "long_stay_rules"],
    label="policy_hotel",
)
