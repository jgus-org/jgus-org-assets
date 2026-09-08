{
  projectRootFile = "flake.nix";
  programs = {
    nixpkgs-fmt.enable = true;
    ruff-format.enable = true;
  };
}
