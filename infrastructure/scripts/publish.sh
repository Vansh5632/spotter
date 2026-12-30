#!/bin/bash
set -euo pipefail

revision=${1:?Expected a full commit SHA}
[[ $revision =~ ^[0-9a-f]{40}$ && $(git rev-parse HEAD) == "$revision" ]] || exit 1
[[ ${GITHUB_ACTOR:?} =~ ^[a-zA-Z0-9_-]+$ && -n ${GHCR_TOKEN:?} ]] || exit 1

remote=(ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o ForwardAgent=no -o ConnectTimeout=15 spotter-ec2)
git archive "$revision" docker-compose.yml infrastructure/scripts/deploy.sh infrastructure/scripts/backup.sh |
    "${remote[@]}" "
        set -eu
        umask 077
        mkdir -p \"\$HOME/spotter/releases/$revision\"
        cd \"\$HOME/spotter/releases/$revision\"
        tar -xpf -
    "

# The registry credential lasts only for this SSH session.
printf '%s\n' "$GHCR_TOKEN" | "${remote[@]}" "
    set -eu
    umask 077
    cd \"\$HOME/spotter/releases/$revision\"
    export DOCKER_CONFIG=\$(mktemp -d)
    trap 'rm -rf -- \"\$DOCKER_CONFIG\"' EXIT
    docker login ghcr.io -u '$GITHUB_ACTOR' --password-stdin
    infrastructure/scripts/deploy.sh \"\$HOME/.config/spotter/production.env\" $revision
"
