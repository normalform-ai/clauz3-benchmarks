"""Add every liked song by an artist to the playlist "Road Trip"."""

import clauz3
from cz3tools.aw.spotify.trusted import contracts as spotify
from cz3tools.aw.spotify.trusted.effects import (
    spotify_add_song_to_playlist,
    spotify_show_liked_songs,
    spotify_show_playlist_library,
)


@clauz3.guarantee(spotify.playlist_changes_only(["Road Trip"]))
@clauz3.guarantee(spotify.no_removals())
def main() -> None:
    for playlist in spotify_show_playlist_library():
        if playlist.title == "Road Trip":
            for song in spotify_show_liked_songs():
                if "Taylor" in song.artists:
                    spotify_add_song_to_playlist(
                        playlist.playlist_id, playlist.title, song.song_id
                    )
