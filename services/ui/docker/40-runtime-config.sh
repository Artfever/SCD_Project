#!/bin/sh
# Writes the settings that are only known when the container starts. Runs before nginx.
set -eu

api_url=${API_URL:-/api}
# The value is placed in a script and a header, so only characters of a URL are accepted
case $api_url in
  *[!A-Za-z0-9:/._-]*)
    echo "API_URL contains characters that are not allowed: $api_url" >&2
    exit 1
    ;;
esac

connect="'self'"
case $api_url in
  //*)
    echo "API_URL needs a scheme: $api_url" >&2
    exit 1
    ;;
  /*) ;;
  http://?* | https://?*)
    origin=$(printf '%s' "$api_url" | sed -E 's#^(https?://[^/]+).*#\1#')
    connect="'self' $origin"
    ;;
  *)
    echo "API_URL must start with /, http:// or https://: $api_url" >&2
    exit 1
    ;;
esac

out=/tmp/ui-runtime
mkdir -p "$out"
printf "window.__APP_CONFIG__ = { apiUrl: '%s' };\n" "$api_url" >"$out/config.js"

csp="default-src 'self'; connect-src $connect; img-src 'self' data:; object-src 'none'"
csp="$csp; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
printf 'set $app_csp "%s";\n' "$csp" >"$out/csp.conf"
