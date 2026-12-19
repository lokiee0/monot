#!/bin/sh
set -eu

if [ $# -ne 3 ]; then
  echo "usage: fill-site.sh SITE_DIR STARS VERSION" >&2
  exit 2
fi
site=$1
stars=$2
version=$3

case $stars in *[!0-9]*) echo "fill-site: stars must be digits or empty: $stars" >&2; exit 2 ;; esac
case $version in ''|*[!0-9A-Za-z.+-]*) echo "fill-site: bad version: $version" >&2; exit 2 ;; esac

if [ -z "$stars" ]; then
  inner=
elif [ "$stars" -lt 1000 ]; then
  inner="★ $stars"
else
  tenths=$(( (stars + 50) / 100 ))
  if [ $((tenths % 10)) -eq 0 ]; then
    inner="★ $((tenths / 10))k"
  else
    inner="★ $((tenths / 10)).$((tenths % 10))k"
  fi
fi
[ -z "$inner" ] || inner="$inner<span class=\"sr-only\"> stars</span>"

files=$(grep -rl 'data-stars>' "$site" --include='*.html' || true)
if [ -z "$files" ]; then
  echo "fill-site: no data-stars span under $site" >&2
  exit 1
fi
grep -q '"softwareVersion"' "$site/index.html" || {
  echo "fill-site: no softwareVersion line in $site/index.html" >&2
  exit 1
}

for f in $files; do
  sed "s|data-stars>[^<]*\(<span class=\"sr-only\">[^<]*</span>\)\{0,1\}</span>|data-stars>$inner</span>|g" "$f" > "$f.tmp"
  mv "$f.tmp" "$f"
done
sed "s|\(\"softwareVersion\": *\"\)[^\"]*\"|\1$version\"|" "$site/index.html" > "$site/index.html.tmp"
mv "$site/index.html.tmp" "$site/index.html"
