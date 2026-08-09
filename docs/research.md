# Landscape review and opportunity evidence

Review date: **2026-08-08**. Search surface: GitHub repository search, GitHub code search, general
web search, and public user discussions. Results are a dated sample, not a proof of universal
absence.

## Problem evidence

- The U.S. Department of Energy maintains dedicated [flicker research](https://www.energy.gov/cmei/ssl/flicker-research),
  [measurement and standards](https://www.energy.gov/cmei/ssl/flicker-measurement-and-standards),
  and [flicker basics](https://www.energy.gov/cmei/ssl/flicker-basics) resources. The material makes
  clear that temporal light modulation has multiple visual effects and that measurement remains a
  real technical topic.
- Public discussions repeatedly recommend phone slow motion as an informal check, while also
  showing confusion between the light source, camera frame rate, and rolling bands. Examples:
  [r/Lighting](https://www.reddit.com/r/Lighting/comments/1e8n184/is_there_an_epidemic_of_unhealthy_flickering_leds/),
  [r/iphone](https://www.reddit.com/r/iphone/comments/134hjsz), and
  [LEDStrain forum](https://ledstrain.org/d/1020-slow-mo-camera/).
- The 2026 ISET-LFM paper describes LED flicker as a persistent imaging artifact and publishes a
  simulation dataset for automotive imaging, demonstrating that the problem is still active in
  current research: [paper](https://library.imaging.org/ei/articles/38/16/AVM-105),
  [repository](https://github.com/AyushJam/iset-lfm).

These links establish a problem and an informal user workflow. They do not validate health claims
or make a phone camera a calibrated instrument.

## Reproducible GitHub queries

The following searches were run with GitHub CLI, sorted by stars, plus code search where noted:

```text
"LED flicker" detector
"flicker detector" video
"flicker index" LED
"IEEE 1789" analyzer
led flicker analyzer
lighting flicker meter
temporal light modulation
flicker measurement camera
video luminance fft
high speed video flicker analysis
"percent flicker" language:Python       # code search
"flicker index" language:Python         # code search
"IEEE 1789" language:Python             # code search
```

Exact quoted repository searches returned no direct match for the end-to-end workflow. Broader
searches produced the projects below.

## Closest projects and the remaining gap

| Project | What it does | Why it does not replace FlickerTrace |
| --- | --- | --- |
| [timdeegan/flicker](https://github.com/timdeegan/flicker) | Raspberry Pi Pico plus phototransistor flicker meter | Requires building hardware; serial output workflow; not phone-video evidence packaging |
| [ros-event-camera/frequency_cam](https://github.com/ros-event-camera/frequency_cam) | Real-time frequency images from event cameras | Requires an event camera, ROS/ROS2, and Linux-oriented tooling |
| [AyushJam/iset-lfm](https://github.com/AyushJam/iset-lfm) | Physics-based LED-flicker simulation and automotive dataset | MATLAB/ISET simulation; not measurement of a user's clip |
| [yehia-elsayed/DSP-Light-flicker](https://github.com/yehia-elsayed/DSP-Light-flicker) | Coursework dashboard for synthetic LDR signals | Synthetic 500 Hz signals and GUI; no video ingestion or evidence bundle |
| [samjhill/destrobe](https://github.com/samjhill/destrobe) | Reduces strobing in finished videos | Mitigation/output processing, not source-light screening or alias analysis |

At review time these represented distinct hardware, research, teaching, and remediation niches.
The checked gap was:

> ordinary phone clip or sensor CSV → inspectable luminance trace → observed peak with alias family
> → capture-quality confidence → offline report/raw evidence/hash manifest → repeatable comparison

## Name check

GitHub repository-name search for `flickertrace` returned zero repositories on 2026-08-08. General
web search found an unrelated music title but no software product using this exact name. Names can
be created after any search; this is not a trademark clearance.

## Why this may earn attention

- The input is accessible: a phone clip, not a new sensor purchase.
- The demo has a sharp, teachable reveal: a simulated 310 Hz source appears at 70 Hz under 240 FPS
  sampling, and the report explains why.
- The output is easy to share without uploading private video.
- The tool refuses the common overclaim, which makes it useful to reviewers, accessibility-minded
  users, lighting buyers, and video creators.
- A deterministic CLI and JSON schema allow the same workflow to graduate from one-off screening
  to purchasing comparisons and lab regression checks.

Stars and traffic cannot be guaranteed. Product clarity, a one-command demo, honest limitations,
cross-platform packaging, and a polished evidence artifact are the controllable ingredients.
