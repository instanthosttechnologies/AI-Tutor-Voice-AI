# AI Tutor Voice AI — Step 07.1 UI and Branding Implementation Plan

**Status:** `DRAFT — AWAITING OWNER APPROVAL (NOT IMPLEMENTED)`  
**Date:** 31 December 2026

> [!IMPORTANT]
> This plan is documentation only. Zero UI changes, login screens, logo swaps, or layout edits will be implemented until explicit owner approval.

## 1. Scope & Objectives

1. Integrate the approved **Brainmagic AI Tutor** brand identity (official logo assets, color palette, typography, and header).
2. Promote the verified **two-column conversational layout** (Live Transcript left, 3D Avatar + controls right) from `/avatar3d-preview` into the main application shell.
3. Introduce an **approved Login screen** backed by the existing Step 07 authentication API (`POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, `GET /api/v1/auth/me`, `POST /api/v1/auth/ws-ticket`).
4. Keep `AuthClient` access tokens strictly in memory (`localStorage` prohibited) and preserve single-use WebSocket ticket acquisition.
5. Preserve the approved conversation control bar (`Start Conversation` when idle; exactly **3 controls**: `Mute/Unmute`, `Pause/Resume`, `End` when active).
6. Support future swap-in of an approved rigged `.glb` human presenter via the existing `GltfCharacterLoader` + `CharacterModelAdapter` without disturbing the reused 3D robot.

## 2. Planned Phases (Post-Approval)

| Phase | Deliverable | Verification Gate |
|---|---|---|
| **07.1.A — Brand Tokens & Assets** | Add official Brainmagic logos, theme tokens, and responsive header | Visual owner review + `tsc --noEmit` |
| **07.1.B — Login & Auth Shell** | Minimal email/password Login form wired to existing `AuthClient` (no public registration) | Login/refresh/logout E2E + `AUTH_ENABLED=true` |
| **07.1.C — Main Conversational View** | Promote verified two-column transcript + 3D avatar layout with 3 active controls | 7/7 responsive resolutions + zero console errors |
| **07.1.D — Audio & Bilingual Polish** | Optional Hindi/English toggle & audio indicator; ready for live Nova Sonic speech | Full regression (`361+` tests) + live voice check |

## 3. Prerequisites Before Implementation

- Explicit owner approval of this plan and final UI mockups/Figma.
- Official authorized Brainmagic logo files & color specifications.
- Owner sign-off on Step 07 offline acceptance (including manual English speech listening check).
