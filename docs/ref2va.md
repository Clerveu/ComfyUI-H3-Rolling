[Back to the front page](../README.md)

> The older video-to-video boxes (H3 Rolling Ref2VA, H3 Rolling Source, H3 Rolling Picture). They are still in the pack and unchanged. This page is their notes as they stood before version 2; it has not been revised since.

# H3 Rolling Ref2VA

Long video-to-video in one node. H3 is trained on 5-15 second clips. The usual way to go longer is to chain continuations, and over many hand-offs contrast, sheen and blemishes compound. This node never chains: every chunk is rendered fresh against its own slice of the source video, and each seam gets a short bridge clip pinned to the end of one chunk and the start of the next.

- **Works well:** one subject who stays in frame, with a fairly steady camera.
- **Still rough:** the subject leaving or entering frame, crowds and several similar-looking people, and big fast moves that land right on a seam.

On a 70 second test clip with structure lock on, 8 of 10 seams were close to invisible and the two that weren't were head turns.

### H3 Rolling Source (scrub)
Pick or upload a video, scrub the built-in player and set the start and end points. It outputs frames at 24 fps (any input frame rate is resampled) and the soundtrack. `short_edge` shrinks the source: it's only choreography, and 480 is plenty for most clips.

**Queue batch** (button under the player): splits the selected range into slices of the Rolling Ref2VA node's `chunk_seconds` and queues one single-chunk job per slice. No bridges, no stitching.

### H3 Rolling Ref2VA

```
UNET loader ---------> model
CLIP loader ---------> clip
VAE loader (video) --> vae
VAE loader (audio) --> audio_vae
H3 Rolling Source ---> frames, audio
your character image -> picture_1 (up to 4)
                       |
                 frames, audio --> Video Combine (24 fps)
```

The prompt goes to every chunk and uses the normal H3 tags: `<Picture N>` for your pictures, `<Video 1>` for the source slice, `<Audio 1>` for its soundtrack. The default prompt is a worked example.

| Setting | What it does |
|---|---|
| `megapixels` | Output size. Aspect comes from the source. 0.4 = 864x480 at 16:9. |
| `chunk_seconds` | Length of each independent chunk. 5 is a good default. |
| `bridge_frames` | Length of each seam bridge. |
| `pin_mode` | How a bridge holds the frames it shares with its chunks. `keyframe`: passed as H3 keyframe guides, joins are short crossfades. `mask`: the chunks' real latents held under a mask, joins are plain cuts. |
| `soundtrack` | `generated`, `source` (the original audio untouched) or `silent`. |
| `handoff` | `bridge` is the default. `pixel` and `latent` chain each chunk off the previous one and `none` crossfades independent chunks; they are there for comparison. |

### Structure lock
Independent chunks can disagree on framing. With structure lock on, SAM3 tracks the person being replaced, the node draws an edge map of the source with that person cut out, and feeds it to the H3 Fun ControlNet as a control video. The background edges pin camera, framing and zoom to the source while the person is drawn fresh.

- Needs the SAM3 checkpoint in `models/checkpoints` (`sam3.1_multiplex_fp16.safetensors`) and the H3 Fun ControlNet Union patch in `models/model_patches` (`minimax_h3_fun_controlnet_union_pruned_int8_convrot.safetensors`).
- `lock_track`: who to track, in plain words. `lock_grow`: slack around them. `lock_max_people`: how many matches SAM3 may keep.
- `lock_preview_only` writes a preview of the tracking and stops. Worth checking before a long render.

### Per-chunk dialogue
With `dialogue` on, the node transcribes the source soundtrack (WhisperX, word timestamps, speaker diarization) and gives every chunk and bridge only the words spoken inside its own frames, as `<d>[English] ...</d>`.

- `dialogue = preview only` transcribes, prints every piece's lines and renders nothing.
- `speakers` says who each label is, one per line: `SPEAKER_00 = <Subject 1>`.
- Needs WhisperX, either in ComfyUI's Python or in another Python named by the `H3_WHISPER_PY` environment variable. Diarization needs `HF_TOKEN`.

### Prompting tips
- Don't describe camera moves in the prompt. The same prompt goes to every chunk, so "slow push-in" makes every chunk zoom.
- For character swaps, describe what the new character looks like and leave the motion to `<Video 1>`.
