param(
    [ValidateSet('probe','wait')][string]$Mode = 'probe',
    [string]$ExpectedVersion = '3.3.134'
)
$uri = 'http://127.0.0.1:8080/api/health'
try {
    $r = Invoke-RestMethod -Uri $uri -Method Get -TimeoutSec 2
} catch {
    exit 1 # No server responded.
}
$version = [string]$r.runtime_version
$schema = [string]$r.workspace_schema_status
if (-not $version.StartsWith($ExpectedVersion, [System.StringComparison]::OrdinalIgnoreCase) -or $schema -ne 'READY') {
    Write-Output ("INCOMPATIBLE_SERVER runtime_version='{0}' workspace_schema_status='{1}' database_path='{2}'" -f $version, $schema, [string]$r.database_path)
    exit 2 # Port is occupied by a stale/unknown build or an unhealthy schema.
}
exit 0
