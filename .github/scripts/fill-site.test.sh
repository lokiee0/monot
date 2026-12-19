#!/bin/sh
set -eu

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

expected=$(grep -rl 'data-stars>' "$root/website" --include='*.html' | wc -l | tr -d ' ')
[ "$expected" -gt 0 ] || { echo "FAIL: website has no data-stars span" >&2; exit 1; }

check() {
  stars=$1
  want=$2
  rm -rf "$tmp/site"
  cp -R "$root/website" "$tmp/site"
  sh "$here/fill-site.sh" "$tmp/site" "$stars" 9.8.7
  got=$(grep -rlF "data-stars>$want</span>" "$tmp/site" --include='*.html' | wc -l | tr -d ' ')
  total=$(grep -rl 'data-stars>' "$tmp/site" --include='*.html' | wc -l | tr -d ' ')
  [ "$got" = "$expected" ] && [ "$total" = "$expected" ] || { echo "FAIL: stars '$stars': $got of $expected files hold '$want'" >&2; exit 1; }
  grep -qF '"softwareVersion": "9.8.7",' "$tmp/site/index.html" || { echo "FAIL: stars '$stars': softwareVersion not set" >&2; exit 1; }
  grep -qF 'verified against Monot v0.25.0' "$tmp/site/docs/faq.html" || { echo "FAIL: faq.html version line changed" >&2; exit 1; }
  echo "ok: stars '$stars' -> '$want'"
}

sr='<span class="sr-only"> stars</span>'
check 0 "★ 0$sr"
check 987 "★ 987$sr"
check 1000 "★ 1k$sr"
check 1234 "★ 1.2k$sr"
check 12345 "★ 12.3k$sr"
check '' ''

mkdir "$tmp/bare"
printf '<p>no span</p>\n"softwareVersion": "1.0.0",\n' > "$tmp/bare/index.html"
if sh "$here/fill-site.sh" "$tmp/bare" 5 1.0.0 2>/dev/null; then echo "FAIL: missing span did not fail" >&2; exit 1; fi
printf '<span class="stars" data-stars></span>\n' > "$tmp/bare/index.html"
if sh "$here/fill-site.sh" "$tmp/bare" 5 1.0.0 2>/dev/null; then echo "FAIL: missing softwareVersion did not fail" >&2; exit 1; fi
echo "ok: missing span and missing softwareVersion both exit non-zero"
