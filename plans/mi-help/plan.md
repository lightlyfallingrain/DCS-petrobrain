# Mission Interpreter Help

Architect · 5213f4a74f1521dce774327fd0601f336bb48f3e · **READY FOR IMPLEMENTATION**

## Goal and scope

Give the pilot an in-place command and formation reference while preparing a mission. Help is the third page tab. Its own vertical rail has Command Map selected first and Formation second. Follow E1–E5 in alignment.md. The nested rail follows the Map layer rail’s placement and the existing briefing rail’s tab semantics.

## Design

- In mission-interpreter/static/index.html, retain the two levels of navigation as separate tab groups. Reuse the current vertical tab initialization for each rail by selecting only its own buttons and giving selection an optional callback. Outer selection retains the current scroll restoration, Map loader and navigation card placement. Inner selection changes only the visible topic. Give each rail its own label and each topic a labelled panel.
- Give each topic a titled iframe. Start its request on first selection and keep the loaded frame when switching tabs. Load the initial Command Map when Help first opens. Bound Help to the viewport like Map so each reference scrolls inside its own content area. A narrow display scrolls a formation diagram horizontally while preserving its monospace spacing.
- In the MI HTTP handler, add two exact GET routes for help. Resolve their two checked-in files from the repository root derived from the service module, independently of `--static-dir`. Serve the existing command-map HTML directly. Use an iframe sandbox with scripts allowed and an isolated origin for the command map. Its existing Mermaid CDN module still renders the charts when reachable, with the original diagram text available in the document if it is unavailable.
- Render docs/help/formation.md on request as a small standalone HTML document using the standard library. Support the source’s headings, paragraphs, inline strong text and fenced diagrams. Preserve every diagram space and line break using escaped, unwrapped `pre` content. Escape document content and do not interpret raw HTML or arbitrary link targets. Render the one known repository source link to its public GitHub file using a fixed URL. Set an appropriate UTF-8 content type and keep a missing source failure local to that topic.
- Keep both canonical files as the content sources. Leave the existing static-directory path resolution and mission APIs intact. No new dependency or mission state is needed.

## Sequence and verification

1. Add the exact resource routes and formation rendering. Test both responses through the running HTTP server with no loaded mission, including three preserved diagram blocks and the fixed source link. Check that unrelated repository files cannot be requested.
2. Wire both rails and the frames. Exercise initial selection, pointer and Up/Down/Home/End navigation, independent topic selection, first-open loading and frame reuse. Confirm the Briefing and Map panels still switch normally and that navigation card placement still depends on the outer selection.
3. Run MI format, lint, types, full pytest and Node checks. Verify browser rendering if available, noting whether the command-map CDN could be exercised.

## Decisions Requiring User Input

**Answered** · No open user decision.
