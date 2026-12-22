# Video, motion, music and audio

### Music and audio
- A recorded song to sheet music, lead sheet, chords, parts or score: `song-transcribe` is primary, even when the request says "transcribe" or "sheet music".
- Measuring music rather than producing a score (note-level F1 between two transcriptions, chord rubs in a recording, roughness, spectrogram and pYIN reads, judging generated Strudel or Web Audio music): `listening-to-music`. Inside `song-transcribe` curation, use its `compare_notes.py` and `rubs.py` as extra evidence only.

### Video and motion graphics
- Any video, reel, promo, or trailer: `motion-reel` first. It picks the engine; then load the engine's router.
- 8-second looping UI effect (button to player, chart morph, masked type, particle logo): `motion-effects`. Looping data chart for a post: `animated-chart`. Illustrated explainer in a drawn style: `animate`; code-drawn illustration, loops and films in a named art style: `anidoodle` (its paid narration providers only when asked this turn). Vertical Reel or TikTok version: `reel-export`. Missing `brand.md` / `MOTION.md` for brand-sensitive motion: `brand-intake`.
- HyperFrames rendering is local. Never run `hyperframes feedback` or `hyperframes cloud`/Lambda/Cloud Run, and never use HeyGen TTS or `media-use resolve`, unless asked this turn; keep `HYPERFRAMES_NO_TELEMETRY=1` on every hyperframes command.
- HyperFrames engine: `hyperframes` (router), which hands off to `product-launch-video`, `pr-to-video`, `faceless-explainer`, `motion-graphics`, `music-to-video`, `general-video`, `slideshow`, `embedded-captions`, or `talking-head-recut`.
- Remotion engine: `remotion-best-practices` (router), then `remotion-*`. `remotion` (Stitch) only for Stitch walkthroughs.
- Creative direction: `motion-art-direction`; framing: `shot-composition`; cut rhythm: `beat-sync-editing`; color: `color-motion`; logo stings: `logo-animation`; Adobe After Effects: `after-effects`.

