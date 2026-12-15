# HALO on Apple silicon

Open Launch-HALO.command in the repository root. The launcher uses Homebrew Python 3.14, GTK4, PyGObject, Pycairo, Rust, D-Bus and Apple's Swift compiler. The output tap requires macOS 14.2 or later.

* **Try demo** loops a 32-second instrumental generated from the repository's original preview score. Use Space to pause or resume. The sample lyrics have no recorded vocals.
* **Mac audio** exits the demo and follows the combined sound of all apps, including YouTube. Enable system audio recording for the launching app if prompted. If needed, check System Settings → Privacy & Security → Screen & System Audio Recording, then relaunch. Toggle Mac audio off to stop listening. Starting the demo also stops listening.
* Choose a scene such as Afterdrive and disable Reduce motion to see movement. Edge lighting is optional. Live audio drives frequency bands and beat detection, without browser metadata, lyrics lookup or browser controls. No microphone is used. Captured samples pass through memory to the local Rust meter and are never written to disk.

The Linux instructions and silent demo in the main README apply to the upstream Linux launcher.
