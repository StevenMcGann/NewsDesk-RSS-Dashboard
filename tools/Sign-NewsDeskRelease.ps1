[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Archive,
    [Parameter(Mandatory)][ValidateSet('security','regular')][string]$Kind,
    [Parameter(Mandatory)][string]$SecurityFloor,
    [Parameter(Mandatory)][ValidatePattern('^[0-9a-fA-F]{40}$')][string]$CertificateThumbprint
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$zip = Get-Item -LiteralPath $Archive
if ($zip.PSIsContainer -or $zip.Name -cnotmatch '^NewsDesk-(\d+\.\d+\.\d+)\.zip$') {
    throw 'Select a stable NewsDesk portable ZIP'
}
$version = $Matches[1]
$manifest = $zip.FullName + '.release.json'
$sigPath = $zip.FullName + '.release.sig'
if ((Test-Path -LiteralPath $manifest) -or (Test-Path -LiteralPath $sigPath)) {
    throw 'Manifest or signature already exists; use a fresh verified candidate'
}
$pin = [regex]::Match([IO.File]::ReadAllText((Join-Path $repo 'app\update_signature.py')),
                     '(?m)^PUBLIC_MODULUS_HEX = "([0-9a-fA-F]{768})"\r?$')
if (!$pin.Success) { throw 'This source does not contain a trusted release-signing key' }
$expectedModulus = $pin.Groups[1].Value.ToLowerInvariant()
$cert = Get-Item -LiteralPath "Cert:\CurrentUser\My\$CertificateThumbprint"
if (!$cert.HasPrivateKey -or $cert.NotBefore -gt (Get-Date) -or $cert.NotAfter -le (Get-Date)) {
    throw 'The selected signing certificate is not usable'
}
$rsa = [System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($cert)
try {
    if ($null -eq $rsa -or $rsa.KeySize -ne 3072) { throw 'A 3072-bit RSA private key is required' }
    $public = $rsa.ExportParameters($false)
    if ([Convert]::ToHexString($public.Modulus).ToLowerInvariant() -cne $expectedModulus -or
        [Convert]::ToHexString($public.Exponent) -cne '010001') {
        throw 'The signing certificate does not match the app trust key'
    }
    $sha = (Get-FileHash -LiteralPath $zip.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    $checksum = [IO.File]::ReadAllText($zip.FullName + '.sha256').Trim()
    if ($checksum -cne "$sha *$($zip.Name)") { throw 'The ZIP does not match its published checksum' }
    # Read only the two small source entries. Never execute release content.
    $archiveReader = [IO.Compression.ZipFile]::OpenRead($zip.FullName)
    try {
        function Read-ZipSource([string]$Name) {
            $entries = @($archiveReader.Entries | Where-Object FullName -ceq $Name)
            if ($entries.Count -ne 1 -or $entries[0].Length -gt 65536) {
                throw "Missing or ambiguous package source: $Name"
            }
            $reader = [IO.StreamReader]::new($entries[0].Open(), [Text.Encoding]::UTF8)
            try { $reader.ReadToEnd() } finally { $reader.Dispose() }
        }
        $pkgVersion = [regex]::Match((Read-ZipSource 'NewsDesk/app/config.py'), '(?m)^VERSION = "(\d+\.\d+\.\d+)"\r?$')
        $pkgPin = [regex]::Match((Read-ZipSource 'NewsDesk/app/update_signature.py'), '(?m)^PUBLIC_MODULUS_HEX = "([0-9a-fA-F]{768})"\r?$')
        if (!$pkgVersion.Success -or $pkgVersion.Groups[1].Value -cne $version -or
            !$pkgPin.Success -or $pkgPin.Groups[1].Value.ToLowerInvariant() -cne $expectedModulus) {
            throw 'Package version or trust key differs from the signing source'
        }
    } finally { $archiveReader.Dispose() }
    & py -3.12 (Join-Path $PSScriptRoot 'make_release_manifest.py') $zip.FullName --kind $Kind --security-floor $SecurityFloor
    if ($LASTEXITCODE -ne 0) { throw 'Could not create release manifest' }
    $contents = [IO.File]::ReadAllBytes($manifest)
    $data = [Text.Encoding]::UTF8.GetString($contents) | ConvertFrom-Json
    if ($data.sha256 -cne $sha -or $data.size -ne $zip.Length -or
        (Get-FileHash -LiteralPath $zip.FullName -Algorithm SHA256).Hash.ToLowerInvariant() -cne $sha) {
        throw 'The ZIP changed during signing'
    }
    $signed = $rsa.SignData($contents, [Security.Cryptography.HashAlgorithmName]::SHA256,
                            [Security.Cryptography.RSASignaturePadding]::Pkcs1)
    if (!$rsa.VerifyData($contents, $signed, [Security.Cryptography.HashAlgorithmName]::SHA256,
                          [Security.Cryptography.RSASignaturePadding]::Pkcs1)) {
        throw 'Local signature verification failed'
    }
    $output = [IO.File]::Open($sigPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
    try { $output.Write($signed, 0, $signed.Length) } finally { $output.Dispose() }
    Write-Output "Created and verified $sigPath"
} finally {
    if ($null -ne $rsa) { $rsa.Dispose() }
}
