---
name: ui-test-loop
description: >-
  Test UI work with your own eyes and machines, never the human's. BDD journeys
  plus a screenshot/audit harness, stub seams for undrivable boundaries, and the
  rule that no UI change ships unseen. Use when building or changing any UI
  surface (web panel, HTML view, TUI), when a UI bug report arrives, or when
  setting up browser-driven tests with Playwright or a BDD runner.
---
# UI test loop

Functional selectors can't see overflow, clipped text, or layout shift: and the human
must never be the render farm. Before any UI change is called done, the agent has
**operated** it and **looked** at it. This skill is the mechanism.

## When to invoke

- Building or changing any UI surface (web page, panel, viewer, TUI).
- A UI bug report arrives ("it moves", "it's cut off", "clicking does nothing").
- Setting up Playwright/BDD tests for a new surface.

## The loop, in order

1. **Drive it**: every interactive element gets machine-operated before shipping:
   click it, type into it, double-click it, use it the rude way a user does.
2. **Audit it mechanically**: a screenshot harness that also measures: horizontal
   page overflow, clipped text (`scrollWidth > clientWidth`), bounding-box stability
   across interactions (nothing moves unless the user asked it to move).
3. **Look at the PNGs**: audits catch classes; eyes catch composition. Read the
   screenshots in the conversation; never claim "looks right" from green asserts.
4. **Gate it**: the harness runs in the test board, so a regression fails CI, not
   the human's patience.

## Stub seams first

If a flow can't be driven because a boundary is undrivable (an OS dialog, a network
service, a slow regenerate), **build the stub seam before the second iteration**: an
env-injected command the tests replace (`PANEL_CHOOSER_CMD=./stub.sh`). Drive the
success path with *realistic* inputs: dialogs emit trailing slashes, users
double-click, servers answer slowly. "I tested the parts I could" is the failure
mode, not a mitigation.

Fallback UIs are banned (`coding-principles`, Fail loud): an unavailable native capability
fails loud with the named remedy, never a degraded stand-in that hides the gap.

## Harness recipes

- **BDD journeys** (cucumber-js + Playwright): steps own a `world` holding server,
  browser, page; every `Given` builds a hermetic fixture (throwaway repo, fake
  `XDG_CONFIG_HOME` *and* `HOME`: state probes must never read the developer's real
  machine). One scenario = one user journey, asserted through the page, then through
  the files it wrote.
- **Shots harness** (a single `node shots.mjs OUT_DIR`): serve the real thing against
  a fixture, walk the states (default, toggled, popover open, filtered, narrow, dark),
  screenshot each, run the mechanical audits, exit non-zero on any failure. Extend it
  the same hour a new defect class appears.
- **Anchored geometry**: for popovers/tooltips assert distance-to-anchor, not just
  visibility: "opens *somewhere*" is how disconnected popups ship.
- **Pipelines under `pipefail`**: `big-output | grep -q` SIGPIPEs the writer: capture
  to a variable or use herestrings (`grep -q pattern <<<"$page"`).
- **Selector hygiene**: qualify row locators by kind when names can collide across
  sections (`.row.gloss[data-name=…]`, not `.row[data-name=…]`).

## What the tests must catch (the recurring classes)

Layout shift on interaction · text overflow/clipping at every viewport · dead
controls (rendered but no handler) · raw markup leaking into rendered docs ·
double-click spawning double dialogs · error text truncated or swallowed · a flow
that only works from a fresh page state.

## Related

`code-audit` (assert the effect, not the mock), `coding-principles` (fail loud: no fallback UIs),
`verify-not-assume` pillar 3 (run it, don't reason about it), `agent-behavior`
(don't make the human hand-hold the loop).
