function Get-BridgePin([string]$Address, [string]$Library) {
    $openssl = Join-Path $Library 'openssl.exe'
    if (!(Test-Path -LiteralPath $openssl)) { throw 'Select the Strawberry Perl c\bin folder containing openssl.exe.' }
    $tcp = [Net.Sockets.TcpClient]::new()
    $tls = $null
    $certFile = [IO.Path]::GetTempFileName()
    try {
        $connect = $tcp.ConnectAsync($Address,443)
        if (!$connect.Wait(3500)) { throw 'Bridge HTTPS connection timed out.' }
        $tcp.ReceiveTimeout = 3500
        $tcp.SendTimeout = 3500
        $tls = [Net.Security.SslStream]::new($tcp.GetStream(),$false,{ param($sender,$cert,$chain,$errors) return $true })
        $tls.AuthenticateAsClient($Address)
        [IO.File]::WriteAllBytes($certFile,$tls.RemoteCertificate.GetRawCertData())
        $pem = & $openssl x509 -inform DER -in $certFile -pubkey -noout
        if ($LASTEXITCODE -ne 0) { throw 'Unable to read the Hue Bridge public key.' }
        $der = [Convert]::FromBase64String(($pem | Where-Object {$_ -notmatch '^-----'}) -join '')
        $sha = [Security.Cryptography.SHA256]::Create()
        try { 'sha256//' + [Convert]::ToBase64String($sha.ComputeHash($der)) } finally { $sha.Dispose() }
    } finally {
        if ($tls) { $tls.Dispose() }
        $tcp.Dispose()
        Remove-Item -LiteralPath $certFile -ErrorAction SilentlyContinue
    }
}
function Invoke-Bridge($Bridge,[string]$Resource,[string]$Method='GET',[string]$Body='') {
    $headers = @()
    if ($Bridge.App) { $headers += 'header = "hue-application-key: ' + $Bridge.App + '"' }
    if ($Body) {
        $headers += 'header = "Content-Type: application/json"'
        $headers += 'data = "' + $Body.Replace('"','\"') + '"'
    }
    $response = ($headers -join [Environment]::NewLine) | & curl.exe --silent --show-error --fail --insecure --noproxy '*' --pinnedpubkey $Bridge.Pin --max-time 4 --request $Method --config - "https://$($Bridge.Address)$Resource" 2>$null
    if ($LASTEXITCODE -ne 0) { throw "Bridge HTTPS request failed for $Resource (curl $LASTEXITCODE). Check the IP, LAN and paired bridge." }
    $result = ConvertFrom-Json -InputObject ($response -join [Environment]::NewLine)
    $errors = @($result | ForEach-Object { if ($_.error) {$_.error.description}; foreach ($e in $_.errors) {if ($e) {$e.description}} })
    if ($errors.Count) { throw ($errors -join '; ') }
    $result
}
function Get-AreaChannels($Area,$Services,$Devices,$Lights) {
    foreach ($channel in $Area.channels) {
        $members = @($channel.members | ForEach-Object {$_.service.rid} | Sort-Object -Unique)
        $label = @(
            foreach ($id in $members) {
                $service = $Services | Where-Object id -EQ $id | Select-Object -First 1
                $device = $Devices | Where-Object id -EQ $service.owner.rid | Select-Object -First 1
                $light = $Lights | Where-Object {$_.owner.rid -eq $device.id} | Select-Object -First 1
                if ($light.metadata.name) { $light.metadata.name }
                elseif ($device.metadata.name) { $device.metadata.name }
                else { 'Unknown light' }
            }
        ) -join ' + '
        [pscustomobject]@{ Id=[int]$channel.channel_id; Member=if($members.Count -eq 1){$members[0]}; Label=$label; Text="$label (channel $($channel.channel_id))" }
    }
}
