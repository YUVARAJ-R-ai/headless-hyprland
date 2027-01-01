{
  description = "A Hyprland desktop that nobody sees, for tests and pictures";
  inputs.nixpkgs.url = "github:nixos/nixpkgs/release-25.11";
  outputs = {
    self,
    nixpkgs,
  }: let
    pkgs = nixpkgs.legacyPackages.x86_64-linux;
  in {
    packages.x86_64-linux.default = pkgs.writeShellApplication {
      name = "headless-hyprland";
      runtimeInputs = [
        pkgs.hyprland
        pkgs.dbus
        pkgs.grim
        pkgs.wtype
        # cage offers an older window protocol than Hyprland asks for
        (pkgs.cage.overrideAttrs (o: {
          postPatch = (o.postPatch or "") + ''
            sed -i -E 's/(wlr_xdg_shell_create\([^,]+, )[0-9]+/\16/' cage.c
          '';
        }))
      ];
      text = ''exec ${pkgs.python3}/bin/python3 ${self}/hidden_desktop.py "$@"'';
    };
  };
}
