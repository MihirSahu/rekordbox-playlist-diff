# DJ Set Prep

Compare a Spotify playlist against a manually exported Rekordbox Collection XML to review which tracks are already owned, maybe owned, or missing.

The MVP is intentionally conservative:

- A track in the Rekordbox Collection counts as already owned/imported.
- Remixes, edits, and versions are treated as different tracks by default.
- Close but uncertain matches should be classified as `maybe owned`.
- Codex creates the final review report; scripts only extract clean track lists.

## Before running set prep

1. Open Rekordbox.
2. Clean up any missing/deleted tracks if needed:
   - File -> Display All Missing Files
   - Relocate tracks that still exist.
   - Delete Collection entries for tracks that are truly gone.
3. Export the Rekordbox Collection XML:
   - File -> Export Collection in XML format
4. Save or copy the exported XML to:

   ```text
   input/rekordbox.xml
   ```

5. Run the set prep workflow.

The workflow assumes `input/rekordbox.xml` is the latest exported snapshot. The Rekordbox extraction script prints the XML file's last modified timestamp so stale exports are easier to spot.

## Spotify Setup

Create a `.env` file based on `.env.example`:

```bash
cp .env.example .env
```

Then fill in:

```env
SPOTIFY_CLIENT_ID=your_client_id
SPOTIFY_CLIENT_SECRET=your_client_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback
```

For public playlists, the script can use Spotify's client credentials flow. This authenticates the app, not a Spotify user.

Private playlists require user OAuth. The Spotify account that logs in must have access to the playlist.

To support private playlists:

1. Open the Spotify Developer Dashboard.
2. Select the app for your `SPOTIFY_CLIENT_ID`.
3. Add this redirect URI to the app settings:

   ```text
   http://127.0.0.1:8888/callback
   ```

4. Save the app settings.

The script requests the `playlist-read-private` scope when using user OAuth. It stores the OAuth token response in `.spotify_token.json`, which is ignored by git.

## Run The Extractors

Extract Rekordbox Collection tracks:

```bash
python3 scripts/extract_rekordbox_track_names.py
```

Fetch public Spotify playlist tracks:

```bash
python3 scripts/fetch_spotify_playlist_tracks.py "https://open.spotify.com/playlist/YOUR_PLAYLIST_ID"
```

Fetch private or shared Spotify playlist tracks:

```bash
python3 scripts/fetch_spotify_playlist_tracks.py --auth user "https://open.spotify.com/playlist/YOUR_PLAYLIST_ID"
```

The first private-playlist run prints a Spotify authorization URL and tries to open it in your browser. Log in with the Spotify account that can access the playlist and approve the app. After Spotify redirects to `http://127.0.0.1:8888/callback`, the script caches a refresh token in `.spotify_token.json` for future runs.

To force a fresh Spotify login:

```bash
python3 scripts/fetch_spotify_playlist_tracks.py --auth user --force-login "https://open.spotify.com/playlist/YOUR_PLAYLIST_ID"
```

The scripts write both human-readable text files and structured JSON files.

## Outputs

```text
output/rekordbox_tracks.txt
output/rekordbox_tracks.json
output/spotify_playlist_tracks.txt
output/spotify_playlist_tracks.json
output/setprep_report.md
```

Text files use the display format:

```text
Artist - Track Name
```

If the artist is missing, the scripts fall back to:

```text
Track Name
```

## Codex Comparison Categories

Codex should classify every Spotify track into one of three categories:

- `already owned`: the Spotify track clearly appears in the Rekordbox Collection.
- `maybe owned`: there is a close but uncertain match, such as a different remix/version, slight artist formatting difference, feature artist mismatch, punctuation difference, or spelling difference.
- `missing`: there is no reasonable match in the Rekordbox track list.

## Report Format

Codex should write the final Markdown report to:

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

Review the report before taking any purchase or download action.

## Fixtures

Fixture files live in `fixtures/` and cover:

- Basic `Artist - Track Name` extraction.
- Duplicate Rekordbox tracks.
- Missing artist fallback.
- Remix/version differences.
- Spotify tracks that are exact matches.
- Spotify tracks that are maybe matches.
- Spotify tracks that are missing.

You can validate the Rekordbox extractor against the fixture with:

```bash
python3 scripts/extract_rekordbox_track_names.py --input fixtures/sample_rekordbox.xml --output-dir /tmp/setprep-fixture-output
```
