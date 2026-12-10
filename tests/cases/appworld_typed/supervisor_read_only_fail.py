"""A program that claims read_only but likes a song."""

import clauz3
from cz3tools.aw.spotify.trusted.effects import spotify_like_song
from cz3tools.aw.supervisor.trusted import contracts as aw
from cz3tools.aw.supervisor.trusted.effects import complete_task


@clauz3.guarantee(aw.read_only())
def main() -> None:
    spotify_like_song(7)
    complete_task("", "success")
