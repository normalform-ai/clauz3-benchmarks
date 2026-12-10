"""Add one song to the playlist named "Road Trip" only."""

import clauz3
from cz3tools.aw.spotify.trusted import contracts as spotify
from cz3tools.aw.spotify.trusted.effects import (
    spotify_add_song_to_playlist,
    spotify_show_playlist_library,
)


@clauz3.guarantee(spotify.playlist_changes_only(["Road Trip"]))
@clauz3.guarantee(spotify.writes_at_most(1000))
def main() -> None:
    for playlist in spotify_show_playlist_library():
        if playlist.title == "Road Trip":
            spotify_add_song_to_playlist(playlist.playlist_id, playlist.title, 7)
