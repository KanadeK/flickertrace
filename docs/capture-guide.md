# Phone capture guide

The analyzer cannot repair a weak experiment. Keep baseline and candidate captures as identical as
possible.

## Recommended setup

1. Use the highest genuine sensor frame rate available (240 or 480 FPS is better than 120 FPS).
2. Mount or brace the phone. Keep the light and scene still.
3. Fill a meaningful part of the frame with a diffuse lit surface; avoid pointing at a tiny bare
   emitter if it clips.
4. Lock focus, exposure, white balance, HDR, and frame rate when the camera app allows it.
5. Disable frame interpolation, beauty filters, night mode, and automatic video enhancement.
6. Record at least 3 seconds after exposure settles.
7. Repeat the capture twice. A real stable peak should reproduce under the same setup.
8. Record the phone model, camera app, stated sensor FPS, exposure time, brightness/dimmer level,
   distance, and mains region in your lab notes.

## Find the actual sample rate

Slow-motion files often store a playback rate such as 30 or 60 FPS even though the sensor captured
at 240 FPS. If `flickertrace doctor` works but the report says Nyquist is 15/30 Hz for a slow-motion
clip, inspect the phone/app metadata and rerun with the known sensor rate:

```bash
flickertrace analyze clip.mp4 --fps 240 --output report
```

Do not guess. If the app already expanded or synthesized frames, an FPS override cannot recover the
original sampling process.

## ROI choices

`--roi auto` compares the whole frame and 16 tiles, then chooses a bright, non-saturated region with
repeatable modulation. Always inspect the selected pixel rectangle in `report.json`.

For controlled comparisons, use the same manual ROI:

```bash
flickertrace analyze clip.mp4 --fps 240 --roi 320,180,640,360 --output report
```

Coordinates are `x,y,width,height` in source pixels.

## Comparison protocol

- Same phone, app, lens, position, ROI, FPS, exposure, duration, and ambient light.
- Same lamp dimmer or display brightness setting unless that setting is the independent variable.
- Generate both reports with the same FlickerTrace version.
- Reject or repeat low-confidence captures before comparing them.
