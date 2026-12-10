"""Clearing a playlist removes songs, which no_removals forbids."""

import clauz3
from cz3tools.aw.spotify.trusted import contracts as spotify
from cz3tools.aw.spotify.trusted.effects import (
    spotify_remove_song_from_playlist,
    spotify_show_playlist_songs,
)


@clauz3.guarantee(spotify.playlist_changes_only(["Road Trip"]))
@clauz3.guarantee(spotify.no_removals())
def main() -> None:
    for song in spotify_show_playlist_songs(3):
        spotify_remove_song_from_playlist(3, "Road Trip", song.song_id)
