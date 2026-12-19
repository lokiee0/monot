#!/bin/sh
set -eu

if [ $# -ne 4 ]; then
  echo "usage: fill-site.sh SITE_DIR STARS VERSION RESULT_JSON" >&2
  exit 2
fi
site=$1
stars=$2
version=$3
result=$4

case $stars in *[!0-9]*) echo "fill-site: stars must be digits or empty: $stars" >&2; exit 2 ;; esac
case $version in ''|*[!0-9A-Za-z.+-]*) echo "fill-site: bad version: $version" >&2; exit 2 ;; esac
[ -f "$result" ] || { echo "fill-site: no result file: $result" >&2; exit 1; }
jq empty "$result" 2>/dev/null || { echo "fill-site: not JSON: $result" >&2; exit 1; }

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

jq -Rsj --slurpfile r "$result" '
  def round_half_even: floor as $f | (. - $f) as $d | if $d > 0.5 or ($d == 0.5 and $f % 2 == 1) then $f + 1 else $f end;
  def value($spec):
    ($spec | split(":")) as [$path, $form]
    | (try ($r[0] | getpath($path / ".")
        | if $form == "pct" then "\(100 * .numerator / .denominator | round_half_even)%"
          elif $form == "of" and (.numerator | type) == "number" and (.denominator | type) == "number" then "\(.numerator) of \(.denominator)"
          elif $form == "k" then "\(. / 1000 | round_half_even)k"
          elif $form == null and (type == "number" or type == "string") then tostring
          else null end) catch null) as $text
    | if $text != null and ($text | test("^[0-9A-Za-z .%()+-]+$")) then $text
      else error("fill-site: no usable value for data-eval=\($spec)") end;
  "data-eval=\"(?<spec>[^\"]*)\">[^<]*</" as $element
  | ([scan("data-eval=")] | length) as $n
  | if $n == 0 then error("fill-site: no data-eval element in index.html")
    elif $n != ([match($element; "g")] | length) then error("fill-site: data-eval must be the last attribute of an element that holds only text")
    else gsub($element; "data-eval=\"\(.spec)\">\(value(.spec))</") end
' "$site/index.html" > "$site/index.html.tmp"
mv "$site/index.html.tmp" "$site/index.html"
