# Weavien Public Preview website

The accepted static website is hosted from the `website/` directory in the separate `forrest-lan/Weavien-Public-Homepage-flat` repository. Its `main` branch has a GitHub Actions Pages deployment workflow. The published site uses the project subpath:

`https://forrest-lan.github.io/Weavien-Public-Homepage-flat/`

The website repository retains its own deployment workflow and Pages configuration. The desktop source repository does not deploy a second Pages site. The workflow copies the official Weavien ICO from `website/assets/brand/weavien-app.ico` to the deployed site root and uploads only the current `website/` tree; historical design files outside that tree are not part of the deployment artifact.

The static site uses relative links for the GitHub Pages project path. User documents are under `website/docs/`. Windows downloads remain unavailable until a GitHub Release and distribution terms are approved.

Both repositories use the restrictive Preview License. Public visibility is a Public Preview and is not an open-source license or a grant of unrestricted redistribution or modification rights.
