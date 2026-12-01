# Frame Art Mode photo rotation

Use the Frame's sleep and motion detection to manage Art Mode. In Home
Assistant, run album rotation only while the integration's Art Mode switch is
on. Check the switch again immediately before uploading or selecting artwork
so a rotation stops if the Frame goes to sleep mid-run.

`frame_album_rotation.py` uses Pillow inside Home Assistant Core. Set
`FRAME_ALBUM_ROOT` in each shell command to the existing album directory. Keep
`layout.json`, photos and `rotation.json` there. For existing padded single-photo
exports, also copy `sizes.json`, mapping each filename to its original
`[width, height]`. For newly imported single photos, the importer should include
`source_size: [width, height]` on the slide in `layout.json`. The renderer uses
these dimensions to leave the photo in place and fill its padding with a soft
glow sampled from nearby edges. Portrait pairs use their existing crop metadata
and blend the two palettes in the gap. Full-screen photos retain their framing.

Home Assistant generates the glow locally with Pillow. The existing pick action
renders new slides on demand. Run `python3 frame_album_rotation.py render-all`
with the same `FRAME_ALBUM_ROOT` to populate the cache without changing playback.
The renderer stores new slides in `rendered-glow-v1/`. On the first successful
record or advance, it records the new style and replaces old upload mappings
while preserving the current position. Old slides
and previously uploaded artwork remain available for rollback. Uploads must
continue using `matte_id: none` so the TV does not add another border.

The Mac album exporter uses `Canvas.swift` to produce normalized JPEGs and
supplies original dimensions so Home Assistant can distinguish padding from
the photo. Keep photos, manifests, credentials, addresses, compiled
binaries and deployment backups outside version control.

Run the focused renderer checks with `python3 -m unittest discover -s
scripts/home-assistant -p 'test_*.py'` in an environment with Pillow installed.
