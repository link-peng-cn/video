#!/bin/sh
# Run from macOS Terminal or Git Bash on Windows: sh fetch-upstreams.sh
set -eu
cd "$(dirname "$0")"
mkdir -p third_party

fetch_repo() {
    path="third_party/$1"
    url="https://github.com/$2.git"
    commit=$3
    if [ ! -e "$path" ]; then
        git init -q --object-format=sha1 "$path"
        git -C "$path" remote add origin "$url"
    fi
    if [ ! -e "$path/.git" ] || [ "$(git -C "$path" remote get-url origin)" != "$url" ]; then
        echo "Unexpected checkout at $path" >&2
        return 1
    fi
    head=$(git -C "$path" rev-parse --verify HEAD 2>/dev/null || true)
    if [ "$head" != "$commit" ]; then
        if [ -n "$(git -C "$path" status --porcelain)" ]; then
            echo "Local changes at $path. Commit or stash them before switching revisions." >&2
            return 1
        fi
        git -C "$path" fetch --depth=1 origin "$commit"
        git -C "$path" checkout --detach "$commit"
    fi
    git -C "$path" log -1 --format="$path %h %s"
}

fetch_repo OpenStoryline FireRedTeam/FireRed-OpenStoryline c9e945215586f45c12a61c1951ee9a8e9c43a027
fetch_repo remotion-skills remotion-dev/skills 10b5cd071dbddba63e0cf14f651a0dea529eae53
fetch_repo premiere-pro-mcp hetpatel-11/Adobe_Premiere_Pro_MCP c8477b43f13412e301dc8b8809ceb2ce5bf7c02b
