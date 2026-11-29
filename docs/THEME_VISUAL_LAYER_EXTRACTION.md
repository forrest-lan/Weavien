# Theme visual layer extraction

## Changes
- Consolidated the independent visual refinement layers into `css/theme_visuals.css`.
- The visual stylesheet is now the single owner of theme palette, UI typography treatments, surfaces, controls, radii, shadows and decorative styling previously held in `themes.css`, `visual_refinement.css`, `product.css`, `workbench_finish.css`, and `experience_system.css`.
- Added `appearance.visualStyle` with `refined`, `minimal`, and `classic` profiles in Settings.
- `index.html` loads the consolidated visual layer once, after the reading-theme stylesheet.

## Boundary
This extraction does not move component structure, editor mechanics, document source, CM6 selection/cursor/scroll/measurement, or export behavior into the theme layer. Structural rules that determine component layout remain in their owning component stylesheets. Reading themes remain separate from application appearance themes.

## Validation
Static checks confirm removed stylesheet references, a single consolidated visual stylesheet reference, persisted visual-style selection, and valid ZIP integrity. Desktop GUI regression is still required.
