//! Keep the platform-specific GTK layer-shell runtime optional on GNOME.
use std::os::unix::process::CommandExt;
fn main() {
    let error = std::process::Command::new("/usr/bin/python3")
        .args([
            "-c",
            concat!(
                include_str!("../../../apps/lyrics-app/rims.py"),
                "\n",
                include_str!("../overlay.py")
            ),
        ])
        .exec();
    eprintln!("Unable to launch the GTK overlay: {error}");
    std::process::exit(1);
}
