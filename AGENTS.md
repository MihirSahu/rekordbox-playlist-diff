# AGENTS.md

This project helps prepare DJ sets by comparing Spotify recommendation playlists against a Rekordbox Collection.

## Rules

- Treat Rekordbox files and music folders as read-only.
- Never modify `input/rekordbox.xml`.
- Never modify Rekordbox's internal database.
- Never move, rename, or delete music files.
- Never download tracks automatically.
- Never purchase tracks automatically.
- Only write generated files to the `output/` folder.
- Prefer deterministic scripts for extraction.
- Use Codex reasoning for comparison, fuzzy matching, and source discovery.
- Be conservative with fuzzy matches.
- Treat remixes, edits, and versions as different tracks by default.
- If a match is uncertain, classify it as `maybe owned`.
- Final reports should be reviewable before any action is taken.

## Workflow

When asked to run set prep or compare a Spotify playlist against Rekordbox, do the work in this order:

1. Confirm `input/rekordbox.xml` exists.
   - If it is missing, stop and ask the user to manually export the Rekordbox Collection XML to `input/rekordbox.xml`.
   - Do not create, edit, or overwrite `input/rekordbox.xml`.
2. Surface the Rekordbox XML timestamp so the user can spot stale exports.
   - The extraction script prints this automatically.
3. Extract Rekordbox Collection tracks:

   ```bash
   python3 scripts/extract_rekordbox_track_names.py
   ```

4. Confirm Spotify credentials are available before fetching from Spotify.
   - Use `.env` or environment variables.
   - Never print Spotify secrets.
   - Use the default client credentials flow for public playlists.
   - Use `--auth user` for private or shared playlists the logged-in Spotify account can access.
5. Fetch Spotify playlist tracks from the playlist URL or ID the user provides:

   ```bash
   python3 scripts/fetch_spotify_playlist_tracks.py "<spotify-playlist-url-or-id>"
   ```

6. Read the generated extraction outputs:
   - `output/rekordbox_tracks.txt`
   - `output/rekordbox_tracks.json`
   - `output/spotify_playlist_tracks.txt`
   - `output/spotify_playlist_tracks.json`
7. Compare Spotify tracks against the Rekordbox Collection.
   - Use `Artist - Track Name` as the display identity.
   - Use exact normalized display-name matches for `already owned`.
   - If a track or a remix/edit/mix/version of that track already exists in Rekordbox, classify it as `already owned`, even when the Spotify playlist has a remix/version by another artist.
   - Put close but uncertain matches in `maybe owned`.
   - Put tracks with no reasonable match in `missing`.
8. Classify every Spotify track into exactly one category:
   - `already owned`
   - `maybe owned`
   - `missing`
9. For missing tracks, look for legal source candidates only:
   - Beatport
   - SoundCloud
   - HearThis.at
10. Write the final Markdown report to:

    ```text
    output/setprep_report.md
    ```

    Use this structure:

    ```markdown
    # Set Prep Report

    ## Summary

    - Spotify tracks:
    - Already owned:
    - Maybe owned:
    - Missing:

    ## Missing Tracks

    | Track | Beatport | SoundCloud | HearThis.at | Notes |
    |---|---|---|---|---|

    ## Maybe Owned

    | Spotify Track | Possible Rekordbox Match | Reason |
    |---|---|---|

    ## Already Owned

    | Track | Match |
    |---|---|
    ```

11. Summarize the result with the report path and category counts.

## Deferred Automation

Do not build these scripts unless the user explicitly asks for them:

- `compare_spotify_to_rekordbox.py`
- `generate_source_links.py`
- `generate_report.py`
