# Portable player checks

End users only need HALO.html. These checks are for developers.

From the folder containing HALO.html on Windows with Node.js and Chrome installed, run `.\tests\portable-windows.ps1` in PowerShell. This checks the launcher and runs the browser tests. To test manually, extract the ZIP to a path containing a space. Double-click run-windows.cmd and confirm it opens the included file in your default browser. Check demo sound on physical speakers, switch scenes, drag in audio and lyrics, and seek to a different line. Opening HALO.html directly is also supported.

On a Mac or Ubuntu machine with Node.js and Google Chrome, run:

    sh tests/launcher-check.sh
    npm install --no-save --ignore-scripts --no-audit --no-fund playwright@1.56.1
    CHANNEL=chrome node tests/portable.cjs

The Unix launcher test intercepts the desktop opener and checks the exact file path. The browser tests use local files in a temporary browser profile. They check the decoded demo signal, rendered scene differences, palette, queue, lyrics and seeking. No user music files are opened. They do not check system speaker output, physical GPU performance, or the optional GTK or native Mac players.
