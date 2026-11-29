# Weavien 2.4.7 — Experience Polish Candidate

## Scope

This candidate layers a restrained visual system over the 2.4.6 stable baseline. It does not change CM6, document transactions, Markdown persistence, Workspace/Knowledge services, AI execution, OFES, or the existing official-document pagination pipeline.

## Visual language

- Quiet botanical graphite palette: restrained green accent, neutral surfaces, soft dividers.
- Shared spacing, radius, elevation, control-height and focus-ring tokens.
- More consistent shell, tabs, workspace rows and active states.
- Product-style dialogs: softer dim/blur backdrop, consistent radius/elevation, clearer header/body/footer rhythm, visible keyboard focus.
- Reduced-motion preference remains respected.
- Document preview and editor internals are not geometrically restyled; only presentation accents are refined.

## Writing workflow starters

Two copy-ready Markdown starters are included under `templates/writing/`:

- `information-brief.md`: information collection, facts, progress, issues, recommendations and verification checklist.
- `wechat-article.md`: title/summary, reader-oriented structure, source/image captions and pre-publication checklist.

These are starter files, not a claim of a new in-app template picker or direct WeChat publishing integration. Existing editor, preview and export capabilities remain the execution path.

## Intentionally not included

- No CM6 or editor-state changes.
- No new publishing API or external account integration.
- No Workspace/Knowledge/OFES changes.
- No icon asset replacement in this pass; brand mark receives a restrained CSS finish only.

## Validation

- HTML stylesheet reference checked.
- CSS syntax/braces checked.
- Existing source package builder used for a clean flat ZIP.
- Windows WebView, print output, real-world document workflow and user-specific themes still require manual acceptance.
