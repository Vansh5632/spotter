#!/bin/bash
set -euo pipefail

revision=${1:?Expected a full commit SHA}
[[ $revision =~ ^[0-9a-f]{40}$ && $(git rev-parse HEAD) == "$revision" ]] || exit 1

run=$(gh run list --repo Vansh5632/spotter --workflow deploy.yml --branch main \
    --commit "$revision" --event workflow_dispatch --status success --limit 1 \
    --json databaseId --jq '.[0].databaseId // empty')
if [[ ! $run =~ ^[0-9]+$ ]]; then
    echo "No successful release check on main for $revision." >&2
    exit 1
fi

# Only tracked production inputs travel to the instance. The operator's SSH
# configuration supplies the destination, pinned host key and identity.
git archive "$revision" .dockerignore docker-compose.yml backend contracts \
    frontend/package.json frontend/package-lock.json frontend/index.html \
    frontend/vite.config.ts frontend/tsconfig.json frontend/public frontend/src \
    infrastructure/nginx infrastructure/scripts/deploy.sh infrastructure/scripts/backup.sh |
    ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes -o ForwardAgent=no spotter-ec2 "
        set -eu
        umask 077
        mkdir -p \"\$HOME/spotter/releases\"
        cd \"\$(mktemp -d \"\$HOME/spotter/releases/$revision.XXXXXX\")\"
        # Preserve tracked file modes for Gunicorn's non-root user.
        tar -xpf -
        exec infrastructure/scripts/deploy.sh \"\$HOME/.config/spotter/production.env\" $revision
    "
