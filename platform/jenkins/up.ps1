<#
  Start Jenkins and the registry against the running scd-project cluster.
  Called by `scripts/lab.ps1 delivery`.
#>
# Docker and minikube report progress on stderr, which 'Stop' turns into a failure when output
# is redirected. Native commands are checked through $LASTEXITCODE instead.
$ErrorActionPreference = 'Continue'
$Here = $PSScriptRoot
$Cluster = 'scd-project'

$secrets = Join-Path $Here 'secrets'
New-Item -ItemType Directory -Force $secrets | Out-Null

# Jenkins reaches the API server over the cluster network, not through the Windows port
$address = (minikube -p $Cluster ip).Trim()
if ($LASTEXITCODE -ne 0) { throw 'The cluster is not running' }
$config = kubectl config view --minify --flatten --context $Cluster
if ($LASTEXITCODE -ne 0) { throw 'Could not read the kubeconfig' }
$config = $config -replace 'server: https://[^\s]+', "server: https://${address}:8443"
[IO.File]::WriteAllLines((Join-Path $secrets 'kubeconfig'), [string[]]$config)

$envFile = Join-Path $Here '.env'
if (-not (Test-Path -LiteralPath $envFile)) {
    $password = [guid]::NewGuid().ToString('N')
    Set-Content -LiteralPath $envFile -Value "JENKINS_ADMIN_PASSWORD=$password" -Encoding ascii
}

docker compose --project-directory $Here -f (Join-Path $Here 'compose.yaml') up -d --build
if ($LASTEXITCODE -ne 0) { throw 'Jenkins did not start' }
Write-Host 'Jenkins: http://127.0.0.1:8090  user admin, password in platform/jenkins/.env'
