# jgus-org-assets

Source assets for the jgus-org GitHub organization profile and Pages site. Nix generates the static site and raster variants from the source artwork.

Edit [`logo/render.py`](logo/render.py), which derives the artwork from the supplied wordmark and uses Outfit 600 from [Fontsource Outfit 5.1.1](https://www.npmjs.com/package/@fontsource/outfit/v/5.1.1) ([pinned WOFF2](https://cdn.jsdelivr.net/npm/@fontsource/outfit@5.1.1/files/outfit-latin-600-normal.woff2)). SVGs contain font outlines on a white background; wordmark PNGs use the full SVG canvas at the listed widths, while square avatar PNGs preserve the artwork proportions. The font is fetched during the build and is not checked in.

The generated site contains:

- `logo/avatar.svg` and `logo/avatar-{64,128,256,512,1024}.png`
- `logo/wordmark.svg` and `logo/wordmark-{256,512,1024,2048}.png`
- `index.html` with relative links to the generated assets

Build and inspect the outputs locally with:

```sh
nix build ".#site"
nix flake check
nix fmt
nix develop
```

The development shell includes the tools needed to preview the result:

```sh
nix build ".#site"
python3 -m http.server --directory result 8000
```

The Pages workflow builds on pull requests for validation and publishes on pushes to `main` or a manual workflow run. Enable it once in repository Settings → Pages by selecting **GitHub Actions** as the source. After the first successful deployment, the square avatar is available at [`https://jgus-org.github.io/jgus-org-assets/logo/avatar-512.png`](https://jgus-org.github.io/jgus-org-assets/logo/avatar-512.png).

Generated output and fetched font files stay out of source control; update the Nix source and pinned inputs instead.
