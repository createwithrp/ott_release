#!/usr/bin/env bash
# Local test: fetch, draw slides, show caption. Never publishes anything.
cd "$(dirname "$0")" || exit 1
[ -n "$TMDB_TOKEN" ] || { echo "Set TMDB_TOKEN first"; exit 1; }
[ -n "$OMDB_KEY" ] || echo "Note: OMDB_KEY not set, so no ratings"

python3 ott_radar.py run || exit 1
python3 poster.py "$@" || exit 1

echo; echo "----- CAPTION -----"; cat output/caption.txt; echo; echo

if [ -n "$IG_TOKEN" ]; then
    echo "----- INSTAGRAM TOKEN CHECK -----"
    case "$IG_TOKEN" in
        IG*) url="https://graph.instagram.com/v25.0/me?fields=user_id,username" ;;
        *)   url="https://graph.facebook.com/v25.0/me?fields=id,name" ;;
    esac
    curl -sS --max-time 20 -H "Authorization: Bearer $IG_TOKEN" "$url"; echo
fi

command -v xdg-open >/dev/null && ls output/slides/*.jpg >/dev/null 2>&1 && xdg-open output/slides
