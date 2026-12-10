"""v2: reset the queue to the recommendations and shuffle; nothing else changes."""

import clauz3
from cz3tools.aw.spotify.trusted import contracts as spotify
from cz3tools.aw.spotify.trusted.effects import (
    spotify_add_to_queue,
    spotify_clear_queue,
    spotify_play,
    spotify_show_recommendations,
    spotify_shuffle_queue,
)
from cz3tools.aw.supervisor.trusted import contracts as aw


@clauz3.guarantee(aw.only_apps_change(["spotify"]))
@clauz3.guarantee(spotify.no_playlist_changes())
@clauz3.guarantee(spotify.no_account_changes())
def main() -> None:
    spotify_clear_queue()
    for song in spotify_show_recommendations():
        spotify_add_to_queue("song", song.song_id)
    spotify_shuffle_queue()
    spotify_play("song", 1)
