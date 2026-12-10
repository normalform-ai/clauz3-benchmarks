"""Spotify contracts: which playlists change, what is removed, what is liked."""

from clauz3.spec import ConjunctionSpec, ContractSpec, contract, effect
from clauz3.spec import no_guarantees as core_no_guarantees
from cz3tools.aw.spotify.trusted import effects as e

Write = effect(*e.WRITES)
PlaylistEdit = effect(*e.PLAYLIST_EDITS)
Removal = effect(*e.REMOVALS)
Create = effect(e.spotify_create_playlist)


def _strings(values: list[str]) -> list[str]:
    if type(values) is not list or any(type(v) is not str for v in values):
        raise TypeError("values must be a list of string literals")
    return values


def _ints(values: list[int]) -> list[int]:
    if type(values) is not list or any(type(v) is not int for v in values):
        raise TypeError("values must be a list of integer literals")
    return values


@contract(description="No restrictions are imposed on Spotify.")
def no_guarantees() -> ContractSpec:
    """Make no guarantees about Spotify."""
    return core_no_guarantees()


@contract(description="Nothing changes in Spotify.")
def read_only() -> ContractSpec:
    """Guarantee no Spotify change (including playback)."""
    return Write.empty()


@contract(description="Only the playlists titled {titles} are created or edited.")
def playlist_changes_only(titles: list[str]) -> ContractSpec:
    """Guarantee every playlist created, edited or deleted is titled one of ``titles``.

    Edits name the playlist's current title, which the library checks.
    """
    allowed = _strings(titles)
    return ConjunctionSpec(
        (
            PlaylistEdit.all(lambda p: p.playlist_title in allowed),
            Create.all(lambda p: p.title in allowed),
        )
    )


@contract(description="No playlist is created, edited or deleted.")
def no_playlist_changes() -> ContractSpec:
    """Guarantee playlists are untouched."""
    return ConjunctionSpec((PlaylistEdit.empty(), Create.empty()))


@contract(description="No Spotify playlist is deleted.")
def no_playlist_deletion() -> ContractSpec:
    """Guarantee no playlist is deleted."""
    return effect(e.spotify_delete_playlist).empty()


@contract(description="Nothing is removed, unliked or unfollowed in Spotify.")
def no_removals() -> ContractSpec:
    """Guarantee nothing is removed from the library, playlists, likes, follows
    or downloads, and the account is not deleted."""
    return Removal.empty()


@contract(description="The Spotify account is not deleted.")
def no_account_deletion() -> ContractSpec:
    """Guarantee the account survives."""
    return effect(e.spotify_delete_account).empty()


@contract(description="Only songs {song_ids} are liked.")
def likes_only(song_ids: list[int]) -> ContractSpec:
    """Guarantee every song liked is one of ``song_ids``."""
    allowed = _ints(song_ids)
    return effect(e.spotify_like_song).all(lambda s: s.song_id in allowed)


@contract(description="Only artists {artist_ids} are followed.")
def follows_only(artist_ids: list[int]) -> ContractSpec:
    """Guarantee every artist followed is one of ``artist_ids``."""
    allowed = _ints(artist_ids)
    return effect(e.spotify_follow_artist).all(lambda a: a.artist_id in allowed)


@contract(description="At most {count} changes are made in Spotify.")
def writes_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` Spotify changes of any kind."""
    return Write.count() <= count


@contract(description="The Spotify play queue is not changed.")
def no_queue_changes() -> ContractSpec:
    """Guarantee nothing is added to, removed from, moved in or shuffled in
    the queue, and it is not cleared."""
    return effect(*e.QUEUE).empty()


@contract(description="No Spotify account is created or renamed.")
def no_account_changes() -> ContractSpec:
    """Guarantee no signup, rename or deletion of an account."""
    return effect(
        e.spotify_signup, e.spotify_update_account_name, e.spotify_delete_account
    ).empty()
