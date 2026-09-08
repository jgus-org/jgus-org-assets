{
  description = "jgus organization assets";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    treefmt-nix = {
      url = "github:numtide/treefmt-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs = { self, nixpkgs, treefmt-nix, ... }:
    let
      eachSystem = nixpkgs.lib.genAttrs nixpkgs.lib.systems.flakeExposed;
      treefmt = system:
        let
          pkgs = import nixpkgs { inherit system; };
        in
        treefmt-nix.lib.evalModule pkgs ./treefmt.nix;
      python = system:
        let
          pkgs = import nixpkgs { inherit system; };
        in
        pkgs.python3.withPackages (pythonPackages: [
          pythonPackages.fonttools
          pythonPackages.brotli
          pythonPackages.pillow
        ]);
    in
    {
      formatter = eachSystem (system: (treefmt system).config.build.wrapper);
      packages = eachSystem (system:
        let
          pkgs = import nixpkgs { inherit system; };
          font = pkgs.fetchurl {
            url = "https://cdn.jsdelivr.net/npm/@fontsource/outfit@5.1.1/files/outfit-latin-600-normal.woff2";
            hash = "sha256-keJXU3UIn/V/a80F+dT8f5PTsjqqcy8s1pXpKomZ7Hs=";
          };
        in
        rec {
          site = pkgs.runCommand "jgus-org-assets"
            {
              nativeBuildInputs = [ (python system) pkgs.resvg ];
            } ''
            ${pkgs.lib.getExe (python system)} ${./logo/render.py} \
              --font ${font} \
              --output "''${out}" \
              --resvg ${pkgs.lib.getExe pkgs.resvg}
          '';
          default = site;
        });
      checks = eachSystem (system:
        let
          pkgs = import nixpkgs { inherit system; };
        in
        {
          formatting = (treefmt system).config.build.check self;
          site = pkgs.runCommand "jgus-org-assets-check"
            {
              nativeBuildInputs = [ (python system) ];
            } ''
            ${pkgs.lib.getExe (python system)} ${./logo/verify.py} ${self.packages.${system}.site}
            touch "''${out}"
          '';
        });
      devShells = eachSystem (system:
        let
          pkgs = import nixpkgs { inherit system; };
        in
        {
          default = pkgs.mkShell {
            inputsFrom = [ (treefmt system).config.build.devShell ];
            packages = [
              (python system)
              pkgs.resvg
            ];
          };
        });
    };
}
