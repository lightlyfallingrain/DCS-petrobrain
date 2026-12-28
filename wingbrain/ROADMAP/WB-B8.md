# WB-B8 — Cockpit mask

- [x] **WB-B8 — Cockpit mask** #status/done

Wingbrain uses the wingman aircraft’s copilot mask and defaults to the
Mi-24P copilot mask when the type has no profile. The mask uses DCS pitch
and bank when a valid wingman attitude sample is available, with a level
fallback. Cockpit occlusion gates new visual observations before sightline
requests.
