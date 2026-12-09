$ErrorActionPreference = "Stop"

$env:COMPOSE_BAKE = "false"
$env:DOCKER_BUILDKIT = "0"

docker compose up --build -d
exit $LASTEXITCODE
