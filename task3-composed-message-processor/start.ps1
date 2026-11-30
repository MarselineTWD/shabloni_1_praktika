$ErrorActionPreference = "Stop"

# Buildx in some Docker Desktop versions fails when the project path contains Cyrillic.
$env:COMPOSE_BAKE = "false"
$env:DOCKER_BUILDKIT = "0"

docker compose build initiator
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

docker compose up -d --no-build
exit $LASTEXITCODE

