# Proposed apt build dependencies, all VERIFY

- `build-essential` **VERIFY**: Rust native dependency compilation.
- `pkg-config` **VERIFY**: native library discovery.
- `libsqlite3-dev` **VERIFY**: optional when `rusqlite` uses bundled SQLite.
- `libdbus-1-dev` **VERIFY**: whether zbus needs native D-Bus headers (likely not).
- `libwebkit2gtk-4.1-dev` **VERIFY**: Tauri 2 webview requirements on Ubuntu 24.04 and 26.04.
- `libgtk-3-dev` **VERIFY**: Tauri backend build requirement.
- `libssl-dev` **VERIFY**: selected network TLS backend (provider is not enabled yet).
- `dpkg-dev` **VERIFY**: `.deb` build tooling.

Do not assume this list is necessary, sufficient or a validated install command.
