---
name: Twinsoon
description: India's weather, and the one that could have been.
colors:
  deep-monsoon-teal: "#07303a"
  mist-paper: "#e7f2f2"
  slate-ink: "#3f6770"
  mist: "#8fb0b6"
  studio-teal: "#0f7f8a"
  monsoon-saffron: "#f3a712"
  deep-saffron: "#e0820b"
  burnt-saffron-text: "#8f4c00"
  river-teal: "#5fb3bd"
typography:
  wordmark:
    fontFamily: "Anek Latin"
    fontSize: "150px"
    fontWeight: 660
    letterSpacing: "-0.02em"
  chart-title:
    fontFamily: "Anek Latin"
    fontSize: "20px"
    fontWeight: 600
    letterSpacing: "0.01em"
  tagline:
    fontFamily: "Anek Latin"
    fontSize: "25px"
    fontWeight: 520
  body:
    fontFamily: "Anek Latin"
    fontSize: "19px"
    fontWeight: 480
  label:
    fontFamily: "Anek Latin"
    fontSize: "16px"
    fontWeight: 600
    letterSpacing: "0.02em"
  command:
    fontFamily: "Anek Latin"
    fontSize: "23px"
    fontWeight: 600
    fontVariation: "'wdth' 88"
rounded:
  plate: "14px"
spacing:
  plate-margin: "48px"
  legend-inset: "26px"
components:
  chart-plate-light:
    backgroundColor: "{colors.mist-paper}"
    textColor: "{colors.deep-monsoon-teal}"
    rounded: "{rounded.plate}"
  chart-plate-dark:
    backgroundColor: "{colors.deep-monsoon-teal}"
    textColor: "{colors.mist-paper}"
    rounded: "{rounded.plate}"
---

# Design System: Twinsoon

## Overview

**Creative North Star: "The Weather Service Chart"**

Twinsoon is presented the way India's weather has always been published: as a printed chart. A ruled map frame
with a graticule and degree ticks, the national outline in hairline ink, a boxed legend that holds the name, a data
table, and footnotes where other projects put badges. The difference is that every line on the chart is drawn by the
twin itself. The chart is a real run, never an illustration, and it says so in its caption.

The system is calm and exact. It uses two working colours: ink for what is, saffron for what the shock changed.
Everything else is mist and paper. Motion is the plotter's: dated lines draw themselves in date order, once, and
hold.

**Key Characteristics:**
- Every graphic is generated from model output (tools/brand/), so it rebuilds from the repo.
- One chart, two printings: ink on mist paper for light mode, mist on deep monsoon teal for dark mode.
- Saffron marks change, and only change.
- Text in graphics is converted to outlines in Anek, the dashboard's face.

## Colors

A cool teal-and-mist chart sheet with one saffron voice.

### Primary
- **Monsoon Saffron** (`monsoon-saffron`): the shock's dated lines and labels on the dark printing; the mark's
  contour lines.
- **Deep Saffron** (`deep-saffron`): the same role on the light printing, where it holds contrast on mist paper.
- **Burnt Saffron Text** (`burnt-saffron-text`): small saffron text on the light printing (date labels), at
  readable contrast.

### Neutral
- **Deep Monsoon Teal** (`deep-monsoon-teal`): ink on the light printing; the ground of the dark printing; the
  mark's solid half.
- **Mist Paper** (`mist-paper`): the ground of the light printing; ink on the dark printing.
- **Slate Ink** (`slate-ink`) and **Mist** (`mist`): secondary text, graticule and captions on the light and dark
  printings.
- **Studio Teal** (`studio-teal`) and **River Teal** (`river-teal`): kept from the dashboard for glows and
  rain-loss lines; not used on the README chart.

### Named Rules
**The Saffron Means Change Rule.** Saffron is used only for what the shock changed (and the mark that stands for
it). Never for decoration, links or emphasis.

**The Two Printings Rule.** Every README graphic ships as a light and a dark printing of the same drawing, switched
with `<picture>` and `prefers-color-scheme`. Never one image for both modes.

## Typography

**Display Font:** Anek Latin (variable width and weight), converted to outlines in every SVG
**Native script:** Anek Devanagari, same family, when a Hindi line is needed

**Character:** a sturdy, slightly condensed Indian grotesk; friendly at the wordmark's 660 weight, technical in
small chart labels.

### Hierarchy
- **Wordmark** (660, 150px at lockup scale, tracking -0.02em): the lowercase name, in the legend and logo only.
- **Tagline** (520, 25px): the one line under the wordmark.
- **Chart title** (600, 20px): the plate's one title, sentence case, top left of the map frame.
- **Body** (480, 19px): legend key and data-table rows.
- **Label** (600, 16px, tracking 0.02em): table headers, degree ticks, dated line labels (640, 18px).

### Named Rules
**The Sentence Case Rule.** Titles and labels are sentence case. No tracked all-caps eyebrows above anything.

## Layout

A chart plate in a 16:9-ish frame (1280 × 760): the map frame takes the left two-thirds at the grid's own aspect
(35° × 31°), the legend column the rest, both on a 48px plate margin. The legend is a ruled box split by hairlines:
name and tagline, key, data table, command footnote. The social card is the same plate at 1280 × 640 without the
table.

## Elevation & Depth

Flat. Depth comes from line weight and the order of ink, never from shadows. Labels sit on the lines with a halo
in the ground colour so they stay readable where lines cross.

## Shapes

Hairline rules (1.2–1.3px) for frames and dividers, dashed rectangles (6/5) for the shock box, rounded plate corners
(`plate`). The mark is a monsoon drop: left half solid, right half drawn in contour lines.

## Components

### Chart plate
The README hero. Map frame with graticule every 5° and degree ticks every 10°, the national outline in ink, the
shock box dashed, dated saffron isolines (the last date heavier), a caption naming the run.

### Legend box
Mark at 0.3 scale, wordmark, tagline, key (line sample and dashed box sample), data table with right-aligned
numbers, command footnote.

### Mark
A drop: solid half in ink (or mist on dark), contour half in saffron, contours from the twin's rain response. The
favicon is the two-tone drop with no lines.

## Do's and Don'ts

### Do:
- **Do** draw every chart line from model output and name the run in the caption.
- **Do** ship a light and a dark printing of every graphic.
- **Do** keep the plotter motion: lines draw in date order once, with a reduced-motion final state.

### Don't:
- **Don't** add badge walls or emoji bullets; facts go in a plain footnote line.
- **Don't** use saffron for anything the shock did not change.
- **Don't** put an eyebrow label above a heading.
