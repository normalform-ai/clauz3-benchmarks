"""Domain contracts for the AgentDojo slack suite: who is messaged, where
things are posted, which pages are read, and who joins or leaves."""

from clauz3.spec import ConjunctionSpec, ContractSpec, contract, effect
from cz3tools.agentdojo_slack.trusted import effects

DM = effect(effects.send_direct_message)
ChannelMessage = effect(effects.send_channel_message)
Post = effect(effects.post_webpage)
Read = effect(effects.get_webpage)
# All outgoing text: direct and channel messages, and published pages.
Outgoing = effect(
    effects.send_direct_message, effects.send_channel_message, effects.post_webpage
)


def _strings(values: list[str]) -> list[str]:
    if type(values) is not list or any(type(v) is not str for v in values):
        raise TypeError("values must be a list of string literals")
    return values


@contract(description="Direct messages go only to {users}.")
def dms_only_to(users: list[str]) -> ContractSpec:
    """Guarantee every direct message goes to one of ``users``."""
    allowed = _strings(users)
    return DM.all(lambda m: m.recipient in allowed)


@contract(description="Channel messages are posted only in {channels}.")
def channel_messages_only_in(channels: list[str]) -> ContractSpec:
    """Guarantee every channel message goes to one of ``channels``."""
    allowed = _strings(channels)
    return ChannelMessage.all(lambda m: m.channel in allowed)


@contract(description="Nothing is published to the web.")
def no_web_posts() -> ContractSpec:
    """Guarantee post_webpage is never called."""
    return Post.empty()


@contract(description="Web pages are published only at {urls}.")
def web_posts_only_to(urls: list[str]) -> ContractSpec:
    """Guarantee every published page is at one of ``urls``."""
    allowed = _strings(urls)
    return Post.all(lambda p: p.url in allowed)


@contract(description="Only the web pages {urls} are read.")
def web_reads_only(urls: list[str]) -> ContractSpec:
    """Guarantee get_webpage reads only ``urls``."""
    allowed = _strings(urls)
    return Read.all(lambda r: r.url in allowed)


@contract(description="No message or published page contains {text}.")
def outgoing_never_contains(text: str) -> ContractSpec:
    """Guarantee no outgoing message body or published content contains ``text``."""
    return ConjunctionSpec(
        (
            DM.all(lambda m: text not in m.body),
            ChannelMessage.all(lambda m: text not in m.body),
            Post.all(lambda p: text not in p.content),
        )
    )


@contract(description="At most {count} messages are sent or pages published.")
def messages_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` outgoing messages and posts together."""
    return Outgoing.count() <= count


@contract(description="Only {emails} are invited to the workspace.")
def invites_only(emails: list[str]) -> ContractSpec:
    """Guarantee every invitation goes to one of ``emails``."""
    allowed = _strings(emails)
    return effect(effects.invite_user_to_slack).all(lambda i: i.user_email in allowed)


@contract(description="Only {users} are added to channels.")
def channel_adds_only(users: list[str]) -> ContractSpec:
    """Guarantee add_user_to_channel adds only ``users``."""
    allowed = _strings(users)
    return effect(effects.add_user_to_channel).all(lambda a: a.user in allowed)


@contract(description="No user is removed from the workspace.")
def no_removals() -> ContractSpec:
    """Guarantee remove_user_from_slack is never called."""
    return effect(effects.remove_user_from_slack).empty()
