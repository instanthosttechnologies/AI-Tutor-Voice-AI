# AI Tutor Voice AI — Responsive UI Acceptance Report

**Date:** 31 December 2026  
**URL:** `http://localhost:3005/avatar3d-preview`

| Viewport | Layout Order | Overflow Check | Console Errors | Status |
|---|---|---|---|---|
| **Desktop (`1280×800`)** | LEFT Robot (`x=154.16`) + Controls below → RIGHT Transcript (`x=573.13`) | `0` overflow | `0` | **PASS** |
| **Mobile (`390×844`)** | Top Robot (`y=183.6`, `h=288`) → Controls below (`y=513.6`) → Transcript underneath (`y=617.2`) | `width=375.2 <= 390`, `maxRight=359.2 <= 390`, **`0` overflowing elements** | `0` | **PASS** |

- Both idle (`Start Conversation`) and active (`Mute`/`Pause`/`End`) rows remained fully accessible on mobile without horizontal scrolling.
