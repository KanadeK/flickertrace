# Methodology and limits

## Data path

1. A CSV adapter reads time/luminance values, or OpenCV decodes video frames.
2. Video frames are converted to grayscale. `--roi auto` scores the whole frame plus a 4×4 grid
   using robust p05/p95 modulation with brightness and saturation penalties.
3. The selected ROI becomes one spatial mean-luminance value per sampled frame. Frames are not
   retained in the report.
4. Slightly irregular timestamps are resampled to a uniform grid. Larger irregularity remains a
   confidence penalty and warning.
5. A least-squares linear trend is removed, the trace is normalized by mean luma, a Hann window is
   applied, and an rFFT produces a one-sided amplitude spectrum.
6. The largest eligible peak receives log-parabolic sub-bin interpolation. The median spectrum
   outside a guard band estimates a simple spectral noise floor.

## Reported metrics

- **Observed frequency**: interpolated camera-sampled spectral peak. It is deliberately not named
  `source_frequency`.
- **Observed modulation**: `(p95 - p05) / (p95 + p05) × 100`. Percentiles reduce isolated codec
  outliers; this is not a calibrated photometric percent-flicker value.
- **RMS modulation**: standard deviation of the detrended trace divided by mean luma.
- **Camera flicker-index proxy**: positive area above the trace mean divided by total non-negative
  camera-luma area. Camera response and capture duration prevent standards equivalence.
- **Spectral SNR**: selected peak amplitude divided by the median unguarded spectrum.
- **Segment spread**: relative standard deviation of dominant frequencies estimated from thirds of
  the capture.

## Aliasing

For ideal uniform sampling rate `Fs` and observed first-zone frequency `fo`, candidate source
frequencies include:

```text
f_source = n × Fs ± fo
```

FlickerTrace enumerates positive candidates up to `--max-source-hz` (default 2000 Hz). The table is
an educational ambiguity set, not a complete rolling-shutter camera model. Exposure integration,
sensor readout, frame interpolation, dropped frames, HDR fusion, tone mapping, and compression can
attenuate or generate peaks.

## Confidence score

The score begins at 100 and applies declared penalties for:

- low spectral peak separation;
- short duration or fewer than five observed cycles;
- timestamp irregularity;
- clipped trace samples;
- frequency drift across thirds;
- a peak too close to Nyquist.

`high` is ≥80, `moderate` is 55–79, and `low` is <55. This score answers “how persuasive is this
capture for its own sampled peak?” It does not answer “is this light safe?”

## Deliberate exclusions

FlickerTrace does not compute or claim:

- calibrated luminous flux;
- PstLM or SVM;
- IEEE 1789 compliance or risk classification;
- a medical diagnosis, photosensitive-epilepsy screening result, or workplace certification;
- exact PWM frequency above Nyquist without an independent measurement.

For standards work, use an appropriate photodetector, acquisition bandwidth, calibration, sampling
rate, waveform-processing procedure, and the current governing standard.
