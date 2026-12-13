# SUNDAY_QUIRKS

> **Superseded as the work plan (13 Dec 2026).** The six quirks below are all unchanged, but the
> phased work plan now lives with the code it changes: **`~/apps/partnerbot_official/SUNDAY_QUIRKS.md`**
> (phases Q-01…Q-09, gates, and the standing worker brief in `docs/sunday-quirks/MANAGER.md`).
> This copy is the original dictation and is kept as the wording of record. No dev work happens
> in this repo for these items.

Small UI/behaviour fixes for Partner Bot, dictated by Wes on Sunday 13 Dec 2026.
Each item is a self-contained change. Add to this file only; dev work continues in parallel.

**Prototype status (13 Dec, Marty):** items 4a/4b (sidebar icon + sliding Chats panel,
skeleton rows, scrim/Escape/button close) and item 6 (inset-shadow composer focus) are
built and live in the chatui prototype — commit `dabb606` on `/srv/storage/partner-bot`,
branch `new-chat-port` (local to the Pi; not pushed, no deploy key there). Built in
`ui-prototypes/chat/proto-fx.js` only, so the page still hashes to `shared/ui/chat.html`
(`28e2592c…`). Nothing is in the shipping app yet. Items 1–3 are untouched.

---

## 1. Chat composer textarea: cap height at 9 lines

The chat input is a textarea. It currently grows without limit.

- Max visible height is 9 lines of text. Past that it stops growing and scrolls.
- Height cap must be driven by the actual line-height/font-size, not a hardcoded pixel guess that breaks on font change.
- Still resizable-free: no manual drag handle, auto-grow only up to the cap.
- Single line still collapses back to one row.

---

## 2. Character flash on load: only the selected character may render

Bug: with the "Moth" character selected, exiting and relaunching (or a first-ever load) shows the original spheroid bot character for a second or two before the selected one appears.

- On load, the selected character must be resolved *before* any character geometry is drawn. No spheroid placeholder, no default-character render pass.
- Persisted character choice must be read synchronously from local storage at boot, not after an async fetch resolves.
- While the character is unresolved, render nothing (or a neutral blank stage) rather than a stand-in character — a brief empty stage is acceptable, a wrong character is not.
- Applies to: cold first load, reload, and app restart with a non-default character selected.

---

## 3. New chat: sensible default messages-area height, and persisted window geometry

Two related problems: a new chat opens with a tiny messages area that has to be resized by hand every time, and window size/position are not remembered.

### 3a. Default messages-area height

- When a new chat is opened and there is no stored geometry yet, the messages area default height is 555px.
- "555px" is the *messages area* (the transcript/scroll region), not the whole app window. The composer and chrome sit outside that figure.
- Must not be clamped by a smaller viewport into something unusable — if the window is shorter than 555px + chrome, fall back to the largest sensible height that fits.
- Stored geometry, when present, wins over the 555px default.

### 3b. Persist window size and location

- Capture window position (x, y) and size (width, height) on every move and every resize.
- Persist to local storage; write must be debounced/throttled (e.g. on move/resize end) so dragging does not hammer storage.
- On app restart and on re-opening a chat window, restore the last stored geometry before first paint — no visible jump from a default position/size to the restored one.
- Restore must be clamped to the currently available screen bounds: a window saved on a larger/other monitor must not restore off-screen or unreachable.
- If stored geometry is missing or invalid, fall back to the 555px messages-area default from 3a.

---

## 4. Chat titlebar: sidebar icon opens a GSAP-slid "Chats" panel

Current state: the chat window titlebar has a small circular icon (cyan background) containing a miniature of the bot character, sitting left of the "Partner Bot" title.

### 4a. Replace the avatar icon with a sidebar icon

- Swap the bot-character avatar in the titlebar for a clean, outline-style "sidebar" icon: a rounded outer rectangle divided by a vertical bar, with a narrow panel on the left and a wider panel on the right (matches the Lucide/Feather `panel-left` family — use the shape from Wes's reference image, not the bot face).
- Icon inherits current text colour so it behaves in both themes; same hit area as before, clearly a button (hover/focus states, `aria-label="Chats"`).
- Title text, the "Link" pill on the right, and everything else in the titlebar stay exactly as they are.

### 4b. Clicking it slides in a "Chats" panel

- Clicking the sidebar icon slides a "Chats" panel in horizontally, over the top of the current chat window — it overlays the transcript/composer rather than pushing the layout, so the chat window itself does not resize or reflow.
- Panel slides in from the left edge of the chat window, full height, own background and border, above the chat content in z-order.
- Animation: GSAP tween, `ease: "expo.easeOut"`. Sliding out (close) uses the same ease. Duration ~0.4–0.5s; no bounce, no overshoot.
- Close paths: click the sidebar icon again, click a scrim/backdrop area to the right of the panel, or press Escape. Closing reverses the slide.
- Panel content for now is **skeleton dummy chats only** — placeholder rows (avatar block, title bar, one or two muted sub-lines) that shimmer/pulse. No real chat list wiring, no data fetch, no selection behaviour yet. This is a visual shell to be filled in later.
- Skeleton rows must be visually convincing at the panel's real width; use a handful (8–12) and make the list scrollable inside the panel.
- Must not block or delay the existing chat window's own geometry restore (item 3b) — panel state is separate and starts closed by default.

### 4c. Constraints

- Vanilla JS + plain CSS per AGENTS.md: vendor GSAP locally into the project (`vendor/` or equivalent), no CDN script tag, no build step, no framework.
- Respect `prefers-reduced-motion`: skip the tween and show/hide instantly when set.
- No regression to input focus: opening then closing the panel returns focus to the composer, and typing in the composer while the panel is closed must be unaffected.

---

## 5. Build the sidebar into the chatui prototype (not just the app)

Wes wants items 4a/4b working in the prototype window he launches from the terminal (`chatui`), before any of it lands in the shipping app.

- Deliver it in the prototype's own lane (`ui-prototypes/chat/proto-fx.js` on the Pi), not by editing `index.html`: the page must stay byte-identical to the app's `shared/ui/chat.html` (hash-checked).
- Same spec as 4a/4b: panel-left icon over the avatar slot, GSAP `expo.out` slide, scrim, Escape, skeleton rows, focus returned to the composer.
- The avatar `<img>` must keep its box (transparent, not removed) — `titlebar.js` binds double-click-to-close to it and `popup-motion.js` derives the window's drag bounds from its right edge.
- The port to the shipping app (`shared/ui/chat.html` + `ui.css` + `titlebar.js`) is a separate change, still to be done.

---

## 6. Composer focus state: inset shadow only, faded

The current focus ring on the chat input is ugly.

- Remove the 2px accent outline and the accent border colour on `:focus`.
- Replace with exactly: `box-shadow: inset 0px 3px 8px rgba(0,0,0,0.21)`.
- It must fade in on focus and fade out on blur — no hard switch, no ring.
- Same on both surfaces (prototype lane and the shipping app's `ui.css`).

