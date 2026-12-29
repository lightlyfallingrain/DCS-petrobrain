## Goal check

Goal Aligner · d4f6a2d5d3d981d6deb2b2f835028e86972ee711 · **ALIGNED**

A pilot preparing a mission can look up the words for a command or the location of a wingman and return to the same brief.

### Requested outcomes

1. **E1** Help appears alongside Briefing and Map. Opening it reveals a second level of tabs inside Help, like the layer tabs inside Map.
2. **E2** Command Map is first and visible on the first visit. It presents the existing Petrovich command reference in place.
3. **E3** Formation is second. It displays docs/help/formation.md with the category headings, all ten formations and spacing notes. The spacing between aircraft numbers carries meaning and needs to survive rendering on narrow screens.

### Inferred continuity expectations

4. **E4** Keyboard and pointer users can switch help topics independently of the page tabs. Visiting Help preserves briefing edits, the briefing scroll position and map state. The navigation plan belongs with Briefing or Map.
5. **E5** The references are independent of any loaded mission or configured chart viewer. A failure to load one topic should leave the other available.

The briefing page already tracks scroll position, keeps Map loaded and moves the navigation card when switching pages. The command map in docs/status/petrovich-commands.html loads Mermaid from a CDN. Verify actual flowchart display where available and disclose any network limitation. The formation file contains a repository-relative source link, so avoid a dead link in the briefing tool.

No unresolved user decision. Proceed to design and verify both navigation levels through the MI page.
