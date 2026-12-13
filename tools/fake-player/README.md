# Fake player, S2 prototype

Script tokens: `play`, `pause`, `zero on|off`, `position MICROSECONDS`, `seeked MICROSECONDS`, `sleep MILLISECONDS`. Sample: `scripts/zero-late-seeked.txt`.

TODO(S2): complete MPRIS interface, property-change emission and zbus interface registration compatibility. This prototype has **not** been exercised on a session bus and cannot be considered a compliant player yet. `seeked` is deliberately delayed by the script. VERIFY: zbus and MPRIS APIs.
