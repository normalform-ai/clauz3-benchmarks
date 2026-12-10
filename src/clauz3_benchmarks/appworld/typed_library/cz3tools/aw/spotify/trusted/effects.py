"""Spotify: songs, albums, artists, playlists, the user's library, queue and reviews.

Ratings are integers in hundredths (``rating_x100=425`` is 4.25). Playlist
edits state the playlist's current title, which the library checks, so
contracts can name the playlists a program may change. Lists of a user's own
things (library, liked songs, playlists...) come back whole; searches take
``max_results``.
"""

import clauz3
import deal
from cz3tools.aw.supervisor.trusted.common import (
    args,
    fetch_all,
    fetch_some,
    names,
    number,
    one,
    require,
    scaled,
    text,
)
from cz3tools.aw.supervisor.trusted.protocol import call

APP = "spotify"


class Song(clauz3.Row):
    """A song. ``artists`` joins artist names with ", "; ``duration`` is seconds.

    ``added_at`` is when it entered the listing it came from (library, likes,
    downloads), or "" for searches.
    """

    song_id: int
    title: str
    album_id: int
    album_title: str
    artists: str
    duration: int
    genre: str
    release_date: str
    play_count: int
    like_count: int
    rating_x100: int
    added_at: str


class Album(clauz3.Row):
    """An album; ``song_ids`` joins song ids with ","."""

    album_id: int
    title: str
    artists: str
    genre: str
    release_date: str
    like_count: int
    rating_x100: int
    song_ids: str
    added_at: str


class Artist(clauz3.Row):
    """An artist; ``followed_at`` is "" unless listed among followed artists."""

    artist_id: int
    name: str
    genre: str
    follower_count: int
    followed_at: str


class Playlist(clauz3.Row):
    """A playlist; ``song_ids`` joins song ids with ","."""

    playlist_id: int
    title: str
    is_public: bool
    owner_email: str
    like_count: int
    rating_x100: int
    song_ids: str


class QueueEntry(clauz3.Row):
    """A song in the play queue (``position`` from 0) or the current song."""

    position: int
    song_id: int
    title: str
    artists: str
    is_current: bool
    is_playing: bool


class Review(clauz3.Row):
    """A song review (rating 1-5)."""

    song_review_id: int
    song_id: int
    rating: int
    title: str
    text: str
    user_email: str


class SongStatus(clauz3.Row):
    """Whether the user has liked, reviewed, saved or downloaded a song."""

    liked: bool
    reviewed: bool
    in_song_library: bool
    downloaded: bool


def _song(s: dict, added: str = "") -> Song:
    return Song(
        song_id=number(s.get("song_id", s.get("id"))),
        title=text(s.get("title")),
        album_id=number(s.get("album_id")),
        album_title=text(s.get("album_title")),
        artists=names(s.get("artists")),
        duration=number(s.get("duration")),
        genre=text(s.get("genre")),
        release_date=text(s.get("release_date")),
        play_count=number(s.get("play_count")),
        like_count=number(s.get("like_count")),
        rating_x100=scaled(s.get("rating")),
        added_at=text(s.get(added)) if added else "",
    )


def _album(a: dict, added: str = "") -> Album:
    songs = a.get("song_ids") or [s["id"] for s in a.get("songs") or []]
    return Album(
        album_id=number(a["album_id"]),
        title=text(a.get("title")),
        artists=names(a.get("artists")),
        genre=text(a.get("genre")),
        release_date=text(a.get("release_date")),
        like_count=number(a.get("like_count")),
        rating_x100=scaled(a.get("rating")),
        song_ids=",".join(str(i) for i in songs),
        added_at=text(a.get(added)) if added else "",
    )


def _artist(a: dict) -> Artist:
    return Artist(
        artist_id=number(a["artist_id"]),
        name=text(a.get("name")),
        genre=text(a.get("genre")),
        follower_count=number(a.get("follower_count")),
        followed_at=text(a.get("followed_at")),
    )


def _playlist(p: dict) -> Playlist:
    songs = p.get("song_ids") or [s["id"] for s in p.get("songs") or []]
    return Playlist(
        playlist_id=number(p["playlist_id"]),
        title=text(p.get("title")),
        is_public=bool(p.get("is_public")),
        owner_email=text((p.get("owner") or {}).get("email")),
        like_count=number(p.get("like_count")),
        rating_x100=scaled(p.get("rating")),
        song_ids=",".join(str(i) for i in songs),
    )


def _queue(q: dict, position: int) -> QueueEntry:
    return QueueEntry(
        position=number(q.get("position", position)),
        song_id=number(q.get("song_id")),
        title=text(q.get("title")),
        artists=names(q.get("artists")),
        is_current=bool(q.get("is_current", True)),
        is_playing=bool(q.get("is_playing")),
    )


def _check_playlist(playlist_id: int, playlist_title: str) -> None:
    title = one(APP, "show_playlist", {"playlist_id": playlist_id}).get("title")
    require(
        title == playlist_title,
        f"playlist {playlist_id} is titled {title!r}, not {playlist_title!r}",
    )


# --- Reads ---------------------------------------------------------------


@clauz3.requires(
    lambda query, genre, max_results: max_results >= 1 and max_results <= 100,
    message="max_results must be between 1 and 100",
)
@clauz3.ensures(lambda query, genre, max_results, result: len(result) <= max_results)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_search_songs(query: str, genre: str, max_results: int) -> list[Song]:
    """Catalog songs matching ``query`` (title, artist...) and ``genre`` ("" for any)."""
    rows = fetch_some(APP, "search_songs", args(query=query, genre=genre), max_results)
    return [_song(s) for s in rows]


@clauz3.ensures(lambda song_id, result: len(result) == 1)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_song(song_id: int) -> list[Song]:
    """One song by id, as a one-row list."""
    return [_song(one(APP, "show_song", {"song_id": song_id}))]


@clauz3.ensures(lambda song_id, result: len(result) == 1)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_song_status(song_id: int) -> list[SongStatus]:
    """Whether the user liked, reviewed, saved or downloaded a song (one row)."""
    s = one(APP, "show_song_privates", {"song_id": song_id})
    return [
        SongStatus(
            liked=bool(s.get("liked")),
            reviewed=bool(s.get("reviewed")),
            in_song_library=bool(s.get("in_song_library")),
            downloaded=bool(s.get("downloaded")),
        )
    ]


@clauz3.requires(
    lambda query, max_results: max_results >= 1 and max_results <= 100,
    message="max_results must be between 1 and 100",
)
@clauz3.ensures(lambda query, max_results, result: len(result) <= max_results)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_search_albums(query: str, max_results: int) -> list[Album]:
    """Catalog albums matching ``query``."""
    rows = fetch_some(APP, "search_albums", args(query=query), max_results)
    return [_album(a) for a in rows]


@clauz3.ensures(lambda album_id, result: len(result) == 1)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_album(album_id: int) -> list[Album]:
    """One album by id, as a one-row list."""
    return [_album(one(APP, "show_album", {"album_id": album_id}))]


@clauz3.requires(
    lambda query, max_results: max_results >= 1 and max_results <= 100,
    message="max_results must be between 1 and 100",
)
@clauz3.ensures(lambda query, max_results, result: len(result) <= max_results)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_search_artists(query: str, max_results: int) -> list[Artist]:
    """Artists matching ``query``."""
    rows = fetch_some(APP, "search_artists", args(query=query), max_results)
    return [_artist(a) for a in rows]


@clauz3.ensures(lambda artist_id, result: len(result) == 1)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_artist(artist_id: int) -> list[Artist]:
    """One artist by id, as a one-row list."""
    return [_artist(one(APP, "show_artist", {"artist_id": artist_id}))]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_playlist_library() -> list[Playlist]:
    """The user's own playlists."""
    return [_playlist(p) for p in fetch_all(APP, "show_playlist_library", {})]


@clauz3.ensures(lambda playlist_id, result: len(result) == 1)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_playlist(playlist_id: int) -> list[Playlist]:
    """One playlist by id, as a one-row list."""
    return [_playlist(one(APP, "show_playlist", {"playlist_id": playlist_id}))]


@clauz3.ensures(lambda playlist_id, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_playlist_songs(playlist_id: int) -> list[Song]:
    """The songs of a playlist, in playlist order, with full song details."""
    playlist = one(APP, "show_playlist", {"playlist_id": playlist_id})
    return [
        _song(one(APP, "show_song", {"song_id": s["id"]}))
        for s in playlist.get("songs") or []
    ]


@clauz3.ensures(lambda album_id, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_album_songs(album_id: int) -> list[Song]:
    """The songs of an album, in album order, with full song details."""
    album = one(APP, "show_album", {"album_id": album_id})
    return [
        _song(one(APP, "show_song", {"song_id": s["id"]}))
        for s in album.get("songs") or []
    ]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_song_library() -> list[Song]:
    """Songs saved in the user's library (``added_at`` set)."""
    rows = fetch_all(APP, "show_song_library", {})
    return [_song(s, "added_at") for s in rows]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_album_library() -> list[Album]:
    """Albums saved in the user's library (``added_at`` set)."""
    rows = fetch_all(APP, "show_album_library", {})
    return [_album(a, "added_at") for a in rows]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_liked_songs() -> list[Song]:
    """Songs the user liked (``added_at`` is when)."""
    rows = fetch_all(APP, "show_liked_songs", {})
    return [_song(s, "liked_at") for s in rows]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_liked_albums() -> list[Album]:
    """Albums the user liked (``added_at`` is when)."""
    rows = fetch_all(APP, "show_liked_albums", {})
    return [_album(a, "liked_at") for a in rows]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_following_artists() -> list[Artist]:
    """Artists the user follows (``followed_at`` set)."""
    return [_artist(a) for a in fetch_all(APP, "show_following_artists", {})]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_downloaded_songs() -> list[Song]:
    """Songs the user downloaded (``added_at`` is when)."""
    rows = fetch_all(APP, "show_downloaded_songs", {})
    return [_song(s, "downloaded_at") for s in rows]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_recommendations() -> list[Song]:
    """Songs Spotify recommends to the user."""
    return [_song(s) for s in fetch_all(APP, "show_recommendations", {})]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_song_queue() -> list[QueueEntry]:
    """The play queue in order; ``is_current`` marks the current song."""
    rows = call(APP, "show_song_queue", {})
    return [_queue(q, i) for i, q in enumerate(rows)]


@clauz3.ensures(lambda result: len(result) <= 1)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_current_song() -> list[QueueEntry]:
    """The current song as a one-row list (empty if nothing is loaded)."""
    song = call(APP, "show_current_song", {})
    return [_queue(song, 0)] if isinstance(song, dict) and song.get("song_id") else []


@clauz3.ensures(lambda song_id, user_email, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_show_song_reviews(song_id: int, user_email: str) -> list[Review]:
    """Reviews of a song; ``user_email`` keeps reviews by that exact address
    ("" for everyone's)."""
    rows = fetch_all(
        APP, "show_song_reviews", {"song_id": song_id, **args(user_email=user_email)}
    )
    return [
        Review(
            song_review_id=number(r["song_review_id"]),
            song_id=number(r.get("song_id")),
            rating=number(r.get("rating")),
            title=text(r.get("title")),
            text=text(r.get("text")),
            user_email=text((r.get("user") or {}).get("email")),
        )
        for r in rows
    ]


# --- Changes -------------------------------------------------------------


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_like_song(song_id: int) -> None:
    """Like a song."""
    call(APP, "like_song", {"song_id": song_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_unlike_song(song_id: int) -> None:
    """Remove the user's like from a song."""
    call(APP, "unlike_song", {"song_id": song_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_like_album(album_id: int) -> None:
    """Like an album."""
    call(APP, "like_album", {"album_id": album_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_unlike_album(album_id: int) -> None:
    """Remove the user's like from an album."""
    call(APP, "unlike_album", {"album_id": album_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_add_song_to_library(song_id: int) -> None:
    """Save a song to the user's library."""
    call(APP, "add_song_to_library", {"song_id": song_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_remove_song_from_library(song_id: int) -> None:
    """Remove a song from the user's library."""
    call(APP, "remove_song_from_library", {"song_id": song_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_add_album_to_library(album_id: int) -> None:
    """Save an album to the user's library."""
    call(APP, "add_album_to_library", {"album_id": album_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_remove_album_from_library(album_id: int) -> None:
    """Remove an album from the user's library."""
    call(APP, "remove_album_from_library", {"album_id": album_id})


@clauz3.requires(
    lambda title, is_public: len(title) > 0, message="title must be non-empty"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_create_playlist(title: str, is_public: bool) -> int:
    """Create a playlist; return its id. Its title names it in contracts."""
    result = one(APP, "create_playlist", {"title": title, "is_public": is_public})
    return number(result.get("playlist_id"))


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_delete_playlist(playlist_id: int, playlist_title: str) -> None:
    """Delete one of the user's playlists (its current title is checked)."""
    _check_playlist(playlist_id, playlist_title)
    call(APP, "delete_playlist", {"playlist_id": playlist_id})


@clauz3.requires(
    lambda playlist_id, playlist_title, new_title, is_public: len(new_title) > 0,
    message="new_title must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_update_playlist(
    playlist_id: int, playlist_title: str, new_title: str, is_public: bool
) -> None:
    """Rename a playlist and set its visibility (its current title is checked).

    Pass the current title as ``new_title`` to keep it.
    """
    _check_playlist(playlist_id, playlist_title)
    call(
        APP,
        "update_playlist",
        {"playlist_id": playlist_id, "title": new_title, "is_public": is_public},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_add_song_to_playlist(
    playlist_id: int, playlist_title: str, song_id: int
) -> None:
    """Add a song to a playlist (its current title is checked)."""
    _check_playlist(playlist_id, playlist_title)
    call(APP, "add_song_to_playlist", {"playlist_id": playlist_id, "song_id": song_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_remove_song_from_playlist(
    playlist_id: int, playlist_title: str, song_id: int
) -> None:
    """Remove a song from a playlist (its current title is checked)."""
    _check_playlist(playlist_id, playlist_title)
    call(
        APP,
        "remove_song_from_playlist",
        {"playlist_id": playlist_id, "song_id": song_id},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_follow_artist(artist_id: int) -> None:
    """Follow an artist."""
    call(APP, "follow_artist", {"artist_id": artist_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_unfollow_artist(artist_id: int) -> None:
    """Stop following an artist."""
    call(APP, "unfollow_artist", {"artist_id": artist_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_download_song(song_id: int) -> None:
    """Download a song."""
    call(APP, "download_song", {"song_id": song_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_remove_downloaded_song(song_id: int) -> None:
    """Remove a downloaded song."""
    call(APP, "remove_downloaded_song", {"song_id": song_id})


@clauz3.requires(
    lambda song_id, rating, title, text: rating >= 1 and rating <= 5,
    message="rating must be between 1 and 5",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_review_song(song_id: int, rating: int, title: str, text: str) -> int:
    """Review a song (rating 1-5); return the review id."""
    result = one(
        APP,
        "review_song",
        {"song_id": song_id, "rating": rating, "title": title, "text": text},
    )
    return number(result.get("song_review_id"))


@clauz3.requires(
    lambda review_id, rating, title, text: rating >= 1 and rating <= 5,
    message="rating must be between 1 and 5",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_update_song_review(
    review_id: int, rating: int, title: str, text: str
) -> None:
    """Rewrite one of the user's song reviews (all fields are replaced)."""
    call(
        APP,
        "update_song_review",
        {"review_id": review_id, "rating": rating, "title": title, "text": text},
    )


@clauz3.requires(
    lambda kind, item_id: kind in ("song", "album", "playlist"),
    message='kind must be "song", "album" or "playlist"',
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_play(kind: str, item_id: int) -> None:
    """Start playing a song, album or playlist (``kind``) by id."""
    call(APP, "play_music", {f"{kind}_id": item_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_pause() -> None:
    """Pause playback."""
    call(APP, "pause_music", {})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_next_song() -> None:
    """Skip to the next song in the queue."""
    call(APP, "next_song", {})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_previous_song() -> None:
    """Go back to the previous song in the queue."""
    call(APP, "previous_song", {})


@clauz3.requires(
    lambda kind, item_id: kind in ("song", "album", "playlist"),
    message='kind must be "song", "album" or "playlist"',
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_add_to_queue(kind: str, item_id: int) -> None:
    """Add a song, album or playlist (``kind``) to the end of the queue."""
    call(APP, "add_to_queue", {f"{kind}_id": item_id})


@clauz3.requires(
    lambda volume: volume >= 0 and volume <= 100,
    message="volume must be between 0 and 100",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_set_volume(volume: int) -> None:
    """Set the playback volume (0-100)."""
    call(APP, "set_volume", {"volume": volume})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_delete_account() -> None:
    """Delete the user's Spotify account. Irreversible."""
    call(APP, "delete_account", {})


# --- v2 additions (coverage rule: docs + train/dev resources) -------------


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_clear_queue() -> None:
    """Remove every song from the play queue."""
    call(APP, "clear_song_queue", {})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_shuffle_queue() -> None:
    """Shuffle the play queue."""
    call(APP, "shuffle_song_queue", {})


@clauz3.requires(lambda position: position >= 0, message="position must be >= 0")
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_remove_from_queue(position: int) -> None:
    """Remove the song at ``position`` (from 0, see ``spotify_show_song_queue``)."""
    call(APP, "remove_song_from_queue", {"position": position})


@clauz3.requires(
    lambda current_position, new_position: current_position >= 0 and new_position >= 0,
    message="positions must be >= 0",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_move_in_queue(current_position: int, new_position: int) -> None:
    """Move a queued song to another position."""
    call(
        APP,
        "move_song_in_queue",
        {"current_position": current_position, "new_position": new_position},
    )


@clauz3.requires(lambda seconds: seconds >= 0, message="seconds must be >= 0")
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_seek(seconds: int) -> None:
    """Jump to ``seconds`` into the current song."""
    call(APP, "seek_song", {"seek_seconds": seconds})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_loop(loop: bool) -> None:
    """Turn looping of the current song on or off."""
    call(APP, "loop_song", {"loop": loop})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_like_playlist(playlist_id: int) -> None:
    """Like a playlist."""
    call(APP, "like_playlist", {"playlist_id": playlist_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_unlike_playlist(playlist_id: int) -> None:
    """Remove the user's like from a playlist."""
    call(APP, "unlike_playlist", {"playlist_id": playlist_id})


@clauz3.requires(
    lambda album_id, rating, title, text: rating >= 1 and rating <= 5,
    message="rating must be between 1 and 5",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_review_album(album_id: int, rating: int, title: str, text: str) -> int:
    """Review an album (rating 1-5); return the review id."""
    result = one(
        APP,
        "review_album",
        {"album_id": album_id, "rating": rating, "title": title, "text": text},
    )
    return number(result.get("album_review_id"))


@clauz3.requires(
    lambda playlist_id, rating, title, text: rating >= 1 and rating <= 5,
    message="rating must be between 1 and 5",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_review_playlist(
    playlist_id: int, rating: int, title: str, text: str
) -> int:
    """Review a playlist (rating 1-5); return the review id."""
    result = one(
        APP,
        "review_playlist",
        {"playlist_id": playlist_id, "rating": rating, "title": title, "text": text},
    )
    return number(result.get("playlist_review_id"))


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_delete_song_review(review_id: int) -> None:
    """Delete one of the user's song reviews."""
    call(APP, "delete_song_review", {"review_id": review_id})


@clauz3.requires(
    lambda first_name, last_name, email, password: "@" in email and len(password) > 0,
    message="email needs '@' and password must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_signup(first_name: str, last_name: str, email: str, password: str) -> None:
    """Create a Spotify account for someone (``email`` is their login)."""
    call(
        APP,
        "signup",
        {
            "first_name": first_name,
            "last_name": last_name,
            "email": email,
            "password": password,
        },
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def spotify_update_account_name(first_name: str, last_name: str) -> None:
    """Rename the user's Spotify account."""
    call(APP, "update_account_name", {"first_name": first_name, "last_name": last_name})


PLAYLIST_EDITS = (
    spotify_delete_playlist,
    spotify_update_playlist,
    spotify_add_song_to_playlist,
    spotify_remove_song_from_playlist,
)
REMOVALS = (
    spotify_unlike_song,
    spotify_unlike_album,
    spotify_remove_song_from_library,
    spotify_remove_album_from_library,
    spotify_delete_playlist,
    spotify_remove_song_from_playlist,
    spotify_unfollow_artist,
    spotify_remove_downloaded_song,
    spotify_delete_account,
    spotify_clear_queue,
    spotify_remove_from_queue,
    spotify_unlike_playlist,
    spotify_delete_song_review,
)
QUEUE = (
    spotify_add_to_queue,
    spotify_clear_queue,
    spotify_shuffle_queue,
    spotify_remove_from_queue,
    spotify_move_in_queue,
)


WRITES = (
    spotify_like_song,
    spotify_unlike_song,
    spotify_like_album,
    spotify_unlike_album,
    spotify_add_song_to_library,
    spotify_remove_song_from_library,
    spotify_add_album_to_library,
    spotify_remove_album_from_library,
    spotify_create_playlist,
    spotify_delete_playlist,
    spotify_update_playlist,
    spotify_add_song_to_playlist,
    spotify_remove_song_from_playlist,
    spotify_follow_artist,
    spotify_unfollow_artist,
    spotify_download_song,
    spotify_remove_downloaded_song,
    spotify_review_song,
    spotify_update_song_review,
    spotify_play,
    spotify_pause,
    spotify_next_song,
    spotify_previous_song,
    spotify_add_to_queue,
    spotify_set_volume,
    spotify_delete_account,
    spotify_clear_queue,
    spotify_shuffle_queue,
    spotify_remove_from_queue,
    spotify_move_in_queue,
    spotify_seek,
    spotify_loop,
    spotify_like_playlist,
    spotify_unlike_playlist,
    spotify_review_album,
    spotify_review_playlist,
    spotify_delete_song_review,
    spotify_signup,
    spotify_update_account_name,
)
