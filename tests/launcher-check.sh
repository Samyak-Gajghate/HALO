#!/bin/sh
set -eu
root=$(cd "${1:-.}" && pwd)
case "$(uname -s)" in
  Darwin) launcher=run-macos; opener=open ;;
  Linux) launcher=run-ubuntu; opener=xdg-open ;;
  *) exit 2 ;;
esac
# Capture exactly what would be passed to the OS, without opening a desktop browser in CI.
tmp=$(mktemp -d)
trap 'rm -f "$tmp/$opener"; rmdir "$tmp"' EXIT
cat > "$tmp/$opener" <<'CHECK'
#!/bin/sh
set -eu
test "$#" = 1
test -f "$1"
printf '%s' "$1"
CHECK
chmod +x "$tmp/$opener"
actual=$(cd "$tmp" && PATH="$tmp:$PATH" "$root/$launcher" --portable)
test "$actual" = "$root/HALO.html"
echo "PASS $launcher portable target"
