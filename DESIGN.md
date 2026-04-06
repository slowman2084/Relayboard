# Design System — Agents Whiteboard

## Product Context
- **What this is:** A local-first supervision board for people running many AI tools in parallel. It is not another AI IDE and not an orchestration platform. It is the control surface that helps users see risk, progress, and drop-offs before tasks disappear.
- **Who it's for:** Heavy multi-AI users who juggle many concurrent tasks across terminals, editors, and assistants, and who lose context when the work gets noisy.
- **Space/industry:** Local productivity tooling, operator dashboards, supervision interfaces, developer-adjacent knowledge work tools.
- **Project type:** Local web app / dashboard.

## Aesthetic Direction
- **Direction:** Quiet operations desk
- **Decoration level:** Intentional
- **Mood:** Calm, watchful, precise. The product should feel like a trusted local instrument panel, not a marketing site and not a noisy incident console. It should reduce panic, not manufacture urgency.
- **Reference qualities:** Editorial restraint, terminal-adjacent clarity, air-traffic-control calm, tactile local-tool honesty.

## Typography
- **Display/Hero:** `Space Grotesk` — used sparingly for section anchors and major counts. Gives the product a contemporary technical voice without looking like default SaaS chrome.
- **Body:** `IBM Plex Sans` — highly readable at dense dashboard sizes, neutral enough to carry lots of task information without fatigue.
- **UI/Labels:** `IBM Plex Sans` Medium
- **Data/Tables:** `IBM Plex Mono` — for timestamps, task identifiers, paths, and status metadata. Must use `tabular-nums`.
- **Code:** `IBM Plex Mono`
- **Loading:** Prefer self-hosted fonts. Fallback: Google Fonts for `Space Grotesk` and `IBM Plex Sans`; local/system fallback for `IBM Plex Mono`.
- **Scale:**
  - `xs` 12px / 0.75rem
  - `sm` 13px / 0.8125rem
  - `base` 15px / 0.9375rem
  - `md` 17px / 1.0625rem
  - `lg` 20px / 1.25rem
  - `xl` 24px / 1.5rem
  - `2xl` 32px / 2rem
  - `3xl` 40px / 2.5rem
- **Type rules:**
  - Do not center dashboard copy.
  - Major section labels should be short and firm.
  - Metadata should read as metadata, smaller and more compressed than task content.
  - Use mono only where machine-ness helps comprehension.

## Color
- **Approach:** Restrained
- **Primary:** `#1F3A5F` — deep slate-blue for structural emphasis, trusted navigation, and key UI anchors.
- **Secondary:** `#B46A1F` — warm brass accent for attention markers, selected states, and restrained emphasis. Never use as a full-page wash.
- **Neutrals:**
  - `#F7F5F1` surface-high
  - `#ECE7DE` surface
  - `#D7D0C5` border-soft
  - `#A89F93` text-muted
  - `#5B554D` text-secondary
  - `#26231F` text-primary
- **Semantic:**
  - success `#2E7D5A`
  - warning `#B46A1F`
  - error `#B2433D`
  - info `#366B8A`
- **Dark mode:** Not required for v1. If added later, redesign surfaces instead of inverting them. Reduce accent saturation by 10-15% and keep the supervision hierarchy intact.
- **Color rules:**
  - Avoid purple, neon cyan, and generic blue-to-purple gradients.
  - Color is for meaning, not decoration.
  - `Needs attention` earns stronger contrast, but the app should still feel quiet at rest.

## Spacing
- **Base unit:** 8px
- **Density:** Comfortable-compact
- **Scale:** `2xs(2) xs(4) sm(8) md(16) lg(24) xl(32) 2xl(48) 3xl(64)`
- **Spacing rules:**
  - Tight inside metadata clusters, open between task groups.
  - Cards should breathe vertically more than horizontally.
  - The page should feel scan-friendly, not stuffed.

## Layout
- **Approach:** Grid-disciplined
- **Grid:**
  - mobile: 4 columns
  - tablet: 8 columns
  - desktop: 12 columns
- **Max content width:** 1440px
- **Border radius:**
  - `sm` 4px
  - `md` 8px
  - `lg` 12px
  - `xl` 16px
- **Layout rules:**
  - Use a non-symmetric home layout.
  - `Needs attention` gets the highest visual priority, either left rail on wide screens or top block on narrower screens.
  - `In progress` is the main workspace and should dominate the center.
  - `Recently done` is a compressed confirmation area, never equal in weight to active work.
  - Side panels, if present, should feel tool-like and structural, not like card stacks.

## Motion
- **Approach:** Minimal-functional
- **Easing:** enter(`cubic-bezier(0.22, 1, 0.36, 1)`) exit(`cubic-bezier(0.4, 0, 1, 1)`) move(`cubic-bezier(0.2, 0.8, 0.2, 1)`)
- **Duration:**
  - micro `60-100ms`
  - short `140-220ms`
  - medium `220-320ms`
  - long `320-480ms`
- **Motion rules:**
  - Default state is stillness.
  - Refreshes should feel like calm state replacement, not live-trading flicker.
  - Only escalate motion when risk escalates.
  - Avoid decorative floating effects, blob motion, and attention-seeking pulses.

## Screen Principles
- **Homepage hierarchy:** `Needs attention` first, `In progress` second, `Recently done` third.
- **Card hierarchy:** risk/time first, task/project second, latest progress third.
- **System-state design:** Must distinguish `no tasks`, `no tools connected`, `partial ingestion`, and `snapshot/error degraded` without ambiguity.
- **Interaction style:** Quiet by default. The interface should feel dependable enough that the user trusts it running in the background.
- **Noise control:** Do not surface all raw machine events. Summarize into human-scannable supervision language.

## Responsive Guidance
- **Desktop:** Split-priority layout, with `Needs attention` visually dominant and `In progress` as the main column.
- **Tablet:** Keep `Needs attention` first in reading order, then `In progress`, then `Recently done`. Do not simply shrink the desktop.
- **Mobile:** Treat the experience as a ranked supervision feed, not a mini-kanban. Preserve priority ordering and system-state clarity.

## Accessibility
- Minimum touch target: 44px
- Body text contrast: WCAG AA minimum, aim above 4.5:1 on all primary surfaces
- Never rely on color alone for risk labels; pair with text or icon shape
- Keyboard navigation must follow visual priority order
- Use ARIA landmarks for main dashboard zones
- Support reduced motion by removing non-essential transitions

## Anti-Patterns
- No symmetric three-column SaaS feature-grid look
- No centered dashboard copy blocks
- No decorative icon circles as section framing
- No giant generic hero
- No card mosaics where layout should do the organizing
- No flat “everything is equally important” hierarchy

## Decisions Log
| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-04-04 | Initial design system created | Created by /design-consultation based on the local multi-AI supervision use case and prior office-hours / review decisions |
| 2026-04-04 | Chose quiet operations desk direction | The product must reduce cognitive noise, not add another loud AI surface |
| 2026-04-04 | Locked non-symmetric hierarchy | Supervision value depends on making risk visually dominant |
