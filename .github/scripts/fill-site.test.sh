#!/bin/sh
set -eu

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
result=$root/eval/public/result.json

expected=$(grep -rl 'data-stars>' "$root/website" --include='*.html' | wc -l | tr -d ' ')
[ "$expected" -gt 0 ] || { echo "FAIL: website has no data-stars span" >&2; exit 1; }

check() {
  stars=$1
  want=$2
  rm -rf "$tmp/site"
  cp -R "$root/website" "$tmp/site"
  sh "$here/fill-site.sh" "$tmp/site" "$stars" 9.8.7 "$result"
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
if sh "$here/fill-site.sh" "$tmp/bare" 5 1.0.0 "$result" 2>/dev/null; then echo "FAIL: missing span did not fail" >&2; exit 1; fi
printf '<span class="stars" data-stars></span>\n' > "$tmp/bare/index.html"
if sh "$here/fill-site.sh" "$tmp/bare" 5 1.0.0 "$result" 2>/dev/null; then echo "FAIL: missing softwareVersion did not fail" >&2; exit 1; fi
echo "ok: missing span and missing softwareVersion both exit non-zero"

cat >"$tmp/made-up.json" <<'EOF'
{"version": "7.7.7", "set": {"sessions": 101, "cases": 202, "memories": 303},
 "picks": {"model_calls": 404, "tokens_in": 6500, "tokens_out": 7501},
 "default_install": {
  "precision": {"numerator": 1, "denominator": 8},
  "false_injections": {"numerator": 7, "denominator": 8},
  "nothing_cases_injected": {"numerator": 3, "denominator": 9},
  "useful_not_delivered": {"numerator": 2, "denominator": 11},
  "carry_over": {"numerator": 5, "denominator": 7}}}
EOF
rm -rf "$tmp/site"
cp -R "$root/website" "$tmp/site"
sh "$here/fill-site.sh" "$tmp/site" 5 9.8.7 "$tmp/made-up.json"
got=$(grep -o 'data-eval="[^"]*">[^<]*<' "$tmp/site/index.html" | sed 's/^data-eval="//; s/">/ /; s/<$//' | LC_ALL=C sort)
want='default_install.carry_over:of 5 of 7
default_install.carry_over:pct 71%
default_install.false_injections:of 7 of 8
default_install.false_injections:pct 88%
default_install.nothing_cases_injected:of 3 of 9
default_install.nothing_cases_injected:pct 33%
default_install.precision:of 1 of 8
default_install.precision:pct 12%
default_install.useful_not_delivered:of 2 of 11
default_install.useful_not_delivered:pct 18%
picks.model_calls 404
picks.tokens_in:k 6k
picks.tokens_out:k 8k
set.cases 202
set.memories 303
set.sessions 101
version 7.7.7'
[ "$got" = "$want" ] || { printf 'FAIL: made-up result.json filled:\n%s\n' "$got" >&2; exit 1; }
echo "ok: a made-up result.json fills every data-eval element, half cases round to even"

jq '.version = "0.25.0 (source build)"' "$tmp/made-up.json" >"$tmp/source.json"
rm -rf "$tmp/site"
cp -R "$root/website" "$tmp/site"
sh "$here/fill-site.sh" "$tmp/site" 5 9.8.7 "$tmp/source.json"
grep -qF 'data-eval="version">0.25.0 (source build)<' "$tmp/site/index.html" || { echo "FAIL: source build version not filled" >&2; exit 1; }
echo "ok: a source build version fills"

fails() {
  if sh "$here/fill-site.sh" "$2" 5 1.0.0 "$3" 2>"$tmp/err"; then echo "FAIL: $1 did not fail" >&2; exit 1; fi
  grep -qF "$4" "$tmp/err" || { echo "FAIL: $1: wrong cause:" >&2; cat "$tmp/err" >&2; exit 1; }
  echo "ok: $1 exits non-zero"
}

fails 'a missing result file' "$tmp/site" "$tmp/absent.json" 'no result file'
echo 'not json' >"$tmp/broken.json"
fails 'a result file that is not JSON' "$tmp/site" "$tmp/broken.json" 'not JSON'
for gone in version default_install.carry_over default_install.precision.numerator; do
  jq "del(.$gone)" "$tmp/made-up.json" >"$tmp/short.json"
  fails "a result file without $gone" "$tmp/site" "$tmp/short.json" 'no usable value'
done
jq '.version = "0.25.0<b>"' "$tmp/made-up.json" >"$tmp/markup.json"
fails 'a value that holds <' "$tmp/site" "$tmp/markup.json" 'no usable value'
rm -rf "$tmp/site"
cp -R "$root/website" "$tmp/site"
sed 's/ data-eval="[^"]*"//g' "$root/website/index.html" >"$tmp/site/index.html"
fails 'an index.html without a data-eval element' "$tmp/site" "$result" 'no data-eval element'
sed 's/\(data-eval="[^"]*"\)/\1 class="x"/' "$root/website/index.html" >"$tmp/site/index.html"
fails 'a data-eval that is not the last attribute' "$tmp/site" "$result" 'last attribute'
