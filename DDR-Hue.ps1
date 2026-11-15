param([switch]$SmokeTest,[switch]$TestGamePicker)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
foreach ($file in 'HueDatagrams.cs','MameFeed.cs','MameGame.cs') { Add-Type -Path (Join-Path $PSScriptRoot $file) }
. (Join-Path $PSScriptRoot 'Bridge.ps1')
. (Join-Path $PSScriptRoot 'Mappings.ps1')
. (Join-Path $PSScriptRoot 'GameCatalog.ps1')
[Windows.Forms.Application]::EnableVisualStyles()

$profilePath = Join-Path $PSScriptRoot 'Mappings.json'
$pcDir = Join-Path $env:LOCALAPPDATA 'DDR-Hue'
$pcPath = Join-Path $pcDir 'PC.json'
$keyPath = Join-Path $pcDir 'Pairing.xml'
$settings = [ordered]@{
    Exe='D:\DDR MAME 246\mame.exe'; Game='ddr3mk'; Host='127.0.0.1'; Overlay=$false
    Address=''; Library='C:\Strawberry\c\bin'; Area=''; Marquee=''; Neon=''; MarqueeName='Marquee'; NeonName='Neon'
}
$mapping = [ordered]@{
    H1='halogen 1;body left high+body left low'
    H2='halogen 2;body right high+body right low'
    Woofer='neon woofer;speaker'; Top='neon top'
    White='#FFC894'; Half=50;Full=100;WColor='#3DFFCF';WLevel=75;TColor='#BA65FF';TLevel=75;Mode='Blend'
}
function Read-Settings($Target,$Path) {
    if (Test-Path -LiteralPath $Path) {
        $saved = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json
        foreach ($key in @($Target.Keys)) {
            if ($saved.PSObject.Properties[$key]) { $Target[$key]=$saved.$key }
        }
    }
}
if (!$SmokeTest) { Read-Settings $settings $pcPath; Read-Settings $mapping $profilePath }
function Write-Settings($Object,$Path) {
    $temporary = "$Path.$PID.tmp"
    $Object | ConvertTo-Json | Set-Content -LiteralPath $temporary -Encoding UTF8
    if ([IO.File]::Exists($Path)) { [IO.File]::Replace($temporary,$Path,[NullString]::Value) }
    else { [IO.File]::Move($temporary,$Path) }
}
function Save-PC {
    [IO.Directory]::CreateDirectory($pcDir) | Out-Null
    Write-Settings $settings $pcPath
}
function Read-Pairing {
    if (!(Test-Path -LiteralPath $keyPath)) { throw 'Open Setup and pair the Hue Bridge first.' }
    $keys = Import-Clixml -LiteralPath $keyPath
    [pscustomobject]@{ Address=$settings.Address; Pin=$keys.Pin
        App=[Net.NetworkCredential]::new('',$keys.App).Password
        Client=[Net.NetworkCredential]::new('',$keys.Client).Password }
}
function New-Label($Parent,[string]$Text,[int]$X,[int]$Y,[int]$Width=180,[int]$Height=24) {
    $label = [Windows.Forms.Label]::new()
    $label.Text=$Text; $label.SetBounds($X,$Y,$Width,$Height)
    $label.TextAlign='MiddleLeft'; $Parent.Controls.Add($label)
    $label
}
function New-Button($Parent,[string]$Text,[int]$X,[int]$Y,[int]$Width,[scriptblock]$Action) {
    $button = [Windows.Forms.Button]::new()
    $button.Text=$Text; $button.SetBounds($X,$Y,$Width,30)
    $button.Add_Click($Action); $Parent.Controls.Add($button)
}
function New-Field($Parent,[string]$Label,$Value,[int]$Y,[int]$Width=405) {
    $null=New-Label $Parent $Label 14 $Y 152
    $field=[Windows.Forms.TextBox]::new()
    $field.Text=[string]$Value; $field.SetBounds(166,$Y,$Width,24)
    $Parent.Controls.Add($field)
    $field
}
function New-Choice($Parent,[string]$Label,[int]$Y,[int]$Width=405) {
    $null=New-Label $Parent $Label 14 $Y 152
    $field=[Windows.Forms.ComboBox]::new()
    $field.DropDownStyle='DropDownList'; $field.SetBounds(166,$Y,$Width,24)
    $field.DisplayMember='Text'; $Parent.Controls.Add($field)
    $field
}
function Show-Error($Failure) {
    [Windows.Forms.MessageBox]::Show($Failure.Exception.Message,'DDR Hue','OK','Warning') | Out-Null
}
$form=[Windows.Forms.Form]::new()
$form.Text='DDR Hue'; $form.ClientSize=[Drawing.Size]::new(910,690)
$form.FormBorderStyle='FixedSingle'; $form.MaximizeBox=$false
$form.StartPosition='CenterScreen'; $form.Font=[Drawing.Font]::new('Segoe UI',10)
$gamePicker=New-Choice $form 'DDR version' 53 548
$gamePicker.DropDownWidth=690
$gamePicker.MaxDropDownItems=16
$script:launchedGame=''
function Refresh-Games {
    $previous=if($gamePicker.SelectedItem){$gamePicker.SelectedItem.Id}else{$settings.Game}
    $games=@(Get-MameCatalog $settings.Exe | Sort-Object Text)
    $gamePicker.Items.Clear()
    foreach ($entry in $games) {
        $null=$gamePicker.Items.Add($entry)
        if ($entry.Id -eq $previous) {$gamePicker.SelectedItem=$entry}
    }
    if ($gamePicker.SelectedIndex -lt 0 -and $gamePicker.Items.Count) {$gamePicker.SelectedIndex=0}
    if (!$games.Count) {
        $null=$gamePicker.Items.Add([pscustomobject]@{Id='';Text='No DDR sets found in the configured ROM folders'})
        $gamePicker.SelectedIndex=0
    }
}
New-Button $form 'Scan games' 728 50 117 {
    try {Refresh-Games} catch {Show-Error $_}
}
$mameStatus=New-Label $form 'MAME: waiting' 14 94 880
$bridgeStatus=New-Label $form 'Bridge: ready for setup' 14 122 880
$streamStatus=New-Label $form 'Entertainment: stopped' 14 150 880
$barLabels=@(
    (New-Label $form 'Marquee' 14 186 425 46),
    (New-Label $form 'Neon' 454 186 425 46)
)
foreach ($label in $barLabels) { $label.BorderStyle='FixedSingle'; $label.TextAlign='MiddleCenter' }
$panel=[Windows.Forms.Panel]::new()
$panel.SetBounds(14,250,530,422); $panel.BackColor=[Drawing.Color]::FromArgb(22,29,43)
$form.Controls.Add($panel)
$preview=@{}
[xml]$layout=Get-Content (Join-Path $PSScriptRoot 'Cabinet.lay') -Raw
foreach ($element in $layout.mamelayout.view.element) {
    $name=[string]$element.name
    if (!$name) { continue }
    $b=$element.bounds
    $x=[int]([int]$b.x*.465); $y=85+[int]([int]$b.y*.46)
    $width=[Math]::Max(22,[int]([int]$b.width*.465))
    $caption=switch -Wildcard ($name) {
        'body * high' {'HI'}; 'body * low' {'LO'}; 'lamp*' {'START'}
        'foot * up' {'^'}; 'foot * down' {'v'}; 'foot * left' {'<'}; 'foot * right' {'>'}
        default {'SPEAKER'}
    }
    $label=New-Label $panel $caption $x $y $width ([Math]::Max(21,[int]([int]$b.height*.46)))
    $label.TextAlign='MiddleCenter'; $label.Font=[Drawing.Font]::new('Segoe UI',8)
    $preview[$name]=@($preview[$name] | Where-Object {$_})+@($label)
}
$cabinet=New-Label $panel 'DDR CABINET' 110 145 310 182
$cabinet.TextAlign='MiddleCenter'
$cabinet.ForeColor=[Drawing.Color]::FromArgb(162,182,209)
$cabinet.BackColor=[Drawing.Color]::FromArgb(33,45,62)
$cabinet.BorderStyle='FixedSingle'
$cabinet.SendToBack()
foreach ($i in 0..3) {
    $name=@('halogen 1','halogen 2','neon woofer','neon top')[$i]
    $preview[$name]=@(New-Label $panel $name (8+130*$i) 18 122 32)
}
$signals=[Windows.Forms.ListView]::new()
$signals.SetBounds(558,250,330,422); $signals.View='Details'; $signals.FullRowSelect=$true
$signals.Columns.Add('Received output',241) | Out-Null
$signals.Columns.Add('Value',65) | Out-Null
$form.Controls.Add($signals)
$rows=[Collections.Generic.Dictionary[string,Windows.Forms.ListViewItem]]::new([StringComparer]::Ordinal)
$feed=[MameFeed]::new()
$localFeed=[MameFeed]::new()
$script:gameProcess=$null
$script:lastSnapshot=[DateTime]::MinValue
$script:transport=$null
$script:activeBridge=$null
$script:activeArea=''
$script:channelIds=$null
$script:barNames=@('Marquee','Neon')
$script:sequence=0
$script:nextStatus=[DateTime]::MinValue
$script:demo=$false
$script:demoStarted=[DateTime]::MinValue
$timer=[Windows.Forms.Timer]::new()
$timer.Interval=33
function Stop-Stream {
    if (!$script:transport -and !$script:activeBridge) { return }
    if ($script:transport) { $script:transport.Dispose(); $script:transport=$null }
    try {
        if ($script:activeBridge) {
            Invoke-Bridge $script:activeBridge "/clip/v2/resource/entertainment_configuration/$script:activeArea" PUT '{"action":"stop"}' | Out-Null
        }
        $streamStatus.Text='Entertainment: stopped'
    } catch { $streamStatus.Text="Entertainment: stop could not be confirmed. $($_.Exception.Message)" }
    finally { $script:activeBridge=$null; $script:channelIds=$null; $script:barNames=@('Marquee','Neon') }
}
function Start-Stream {
    if ($script:transport) { return }
    if ($script:demo) { throw 'Turn off Demo before starting the real lights.' }
    if (!$settings.Area -or !$settings.Marquee) { throw 'Choose your area and marquee bar in Setup.' }
    foreach ($file in 'libssl-3-x64__.dll','libcrypto-3-x64__.dll') {
        if (!(Test-Path -LiteralPath (Join-Path $settings.Library $file))) {
            throw 'Select the compatible 64-bit Strawberry Perl c\bin folder in Setup.'
        }
    }
    $bridge=Read-Pairing
    $resource="/clip/v2/resource/entertainment_configuration/$($settings.Area)"
    $area=(Invoke-Bridge $bridge $resource).data | Select-Object -First 1
    $bridgeStatus.Text='Bridge: authenticated'
    if ($area.status -ne 'inactive') { throw 'The Entertainment area is busy. Stop Hue Sync or the old DDR Hue streamer first.' }
    $channels=@(Get-AreaChannels $area @() @() @())
    $selected=@(
        foreach ($rid in @($settings.Marquee,$settings.Neon)) {
            if (!$rid) { continue }
            $matches=@($channels | Where-Object Member -EQ $rid)
            if ($matches.Count -ne 1) { throw 'The area has changed. Rediscover and assign the Play bars in Setup.' }
            $matches[0].Id
        }
    )
    if ($selected.Count -ne $channels.Count -or @($selected | Sort-Object -Unique).Count -ne $selected.Count) {
        throw 'Use a dedicated Entertainment area containing only the assigned Play bars.'
    }
    # CLIP v2 returns the DTLS application identity in an HTTP header.
    $identity=''
    $headers = ('header = "hue-application-key: ' + $bridge.App + '"') | & curl.exe -sSk --fail --noproxy '*' --pinnedpubkey $bridge.Pin --max-time 4 -D - -o NUL -K - "https://$($bridge.Address)/auth/v1" 2>$null
    if ($LASTEXITCODE -eq 0) {
        foreach ($line in $headers) {
            if ($line -match '^hue-application-id:\s*([a-zA-Z0-9_-]+)\s*$') { $identity=$Matches[1] }
        }
    }
    if ($identity -notmatch '^[a-zA-Z0-9_-]+$' -or $bridge.Client -notmatch '^[a-fA-F0-9]{32}$') {
        throw 'The bridge did not provide valid Entertainment credentials. Pair again in Setup.'
    }
    $key=[byte[]]::new(16)
    for ($i=0;$i -lt 16;$i++) { $key[$i]=[Convert]::ToByte($bridge.Client.Substring(2*$i,2),16) }
    $streamStatus.Text='Entertainment: opening DTLS stream'
    $form.Refresh()
    try {
        Invoke-Bridge $bridge $resource PUT '{"action":"start"}' | Out-Null
        $script:activeBridge=$bridge
        $script:activeArea=$settings.Area
        $script:transport=[HueDatagrams]::new($settings.Library,$bridge.Address,$identity,$key)
        $script:channelIds=[int[]]$selected
        $script:sequence=0
        $script:barNames=@($settings.MarqueeName,$settings.NeonName)
        $streamStatus.Text='Entertainment: DTLS connected'
    } catch { Stop-Stream; throw }
}
function Open-Setup {
    if ($script:transport) { [Windows.Forms.MessageBox]::Show('Stop the Hue stream before opening Setup.') | Out-Null; return }
    $dialog=[Windows.Forms.Form]::new()
    $dialog.Text='DDR Hue setup'; $dialog.ClientSize=[Drawing.Size]::new(615,405)
    $dialog.StartPosition='CenterParent';$dialog.Font=$form.Font;$dialog.FormBorderStyle='FixedDialog'
    $dialog.MaximizeBox=$false;$dialog.MinimizeBox=$false
    $script:w=@{ Dialog=$dialog; Areas=@(); Services=@(); Devices=@(); Lights=@(); Pairing=$null }
    $tabs=[Windows.Forms.TabControl]::new()
    $tabs.SetBounds(10,10,595,337);$dialog.Controls.Add($tabs)
    $m=[Windows.Forms.TabPage]::new('1. MAME')
    $h=[Windows.Forms.TabPage]::new('2. Bridge')
    $a=[Windows.Forms.TabPage]::new('3. Entertainment')
    $tabs.TabPages.AddRange(@($m,$h,$a))
    $w.Exe=New-Field $m 'MAME executable' $settings.Exe 16 310
    New-Button $m 'Browse' 482 13 90 {
        $picker=[Windows.Forms.OpenFileDialog]::new()
        $picker.Filter='MAME executable|*.exe'
        if ($picker.ShowDialog($w.Dialog) -eq 'OK') {$w.Exe.Text=$picker.FileName}
        $picker.Dispose()
    }
    $w.Game=New-Field $m 'Manual game fallback' $settings.Game 54
    $w.Host=New-Field $m 'MAME network host' $settings.Host 92
    $w.Overlay=[Windows.Forms.CheckBox]::new()
    $w.Overlay.Text='Show existing MAME cabinet overlay';$w.Overlay.Checked=$settings.Overlay
    $w.Overlay.SetBounds(166,130,383,27);$m.Controls.Add($w.Overlay)
    $null=New-Label $m 'Launch MAME adds -output network on TCP 8000 and a local snapshot script. For an already running MAME, start it with -output network. This app attaches automatically.' 14 179 545 68
    $w.Address=New-Field $h 'Hue Bridge IPv4' $settings.Address 16
    $w.Library=New-Field $h 'OpenSSL folder' $settings.Library 54
    $null=New-Label $h 'For the same bridge and Windows login, use the previous DDR pairing. For a new pairing, press the bridge button and click Pair.' 14 88 545 70
    $w.PairStatus=New-Label $h 'Ready to pair or discover an existing pairing.' 14 207 545 85
    New-Button $h 'Pair' 166 166 95 {
        try {
            $address=[Net.IPAddress]::Parse($w.Address.Text.Trim())
            if ($address.AddressFamily -ne 'InterNetwork') {throw 'Enter the Bridge IPv4 address.'}
            $bridge=[pscustomobject]@{Address=$address.ToString(); Pin=(Get-BridgePin $address.ToString() $w.Library.Text.Trim()); App=''; Client=''}
            $result=Invoke-Bridge $bridge '/api' POST '{"devicetype":"ddr_hue#windows","generateclientkey":true}'
            $bridge.App=@($result)[0].success.username
            $bridge.Client=@($result)[0].success.clientkey
            if ($bridge.App -notmatch '^[a-zA-Z0-9_-]+$' -or $bridge.Client -notmatch '^[a-fA-F0-9]{32}$') { throw 'Pairing did not return a streaming key.' }
            $w.Pairing=$bridge
            $w.PairStatus.Text='Paired. Open Entertainment and click Refresh areas.'
            $bridgeStatus.Text='Bridge: paired on this Windows account'
        } catch { Show-Error $_ }
    }
    New-Button $h 'Use previous DDR pairing' 273 166 224 {
        try {
            $address=[Net.IPAddress]::Parse($w.Address.Text.Trim())
            if ($address.AddressFamily -ne 'InterNetwork') {throw 'Enter the Bridge IPv4 address.'}
            $folder=Join-Path (Split-Path -Parent $w.Exe.Text.Trim()) 'Litra Glow'
            $keys=Import-Clixml -LiteralPath (Join-Path $folder 'bridge-keys.xml')
            $pin=Join-Path $folder 'bridge-pubkey.pem'
            $pem=Get-Content -LiteralPath $pin
            $der=[Convert]::FromBase64String(($pem | Where-Object {$_ -notmatch '^-----'}) -join '')
            $sha=[Security.Cryptography.SHA256]::Create()
            try {$pin='sha256//'+[Convert]::ToBase64String($sha.ComputeHash($der))} finally {$sha.Dispose()}
            $bridge=[pscustomobject]@{Address=$address.ToString();Pin=$pin
                App=[Net.NetworkCredential]::new('',$keys.App).Password
                Client=[Net.NetworkCredential]::new('',$keys.Client).Password}
            if ($bridge.App -notmatch '^[a-zA-Z0-9_-]+$' -or $bridge.Client -notmatch '^[a-fA-F0-9]{32}$') {
                throw 'The previous pairing could not be read. Use the same Windows account as the original DDR setup.'
            }
            Invoke-Bridge $bridge '/clip/v2/resource/entertainment_configuration' | Out-Null
            $w.Pairing=$bridge
            $w.PairStatus.Text='Previous pairing verified. Open Entertainment and click Refresh areas.'
            $bridgeStatus.Text='Bridge: authenticated with previous DDR pairing'
        } catch {Show-Error $_}
    }
    $w.Area=New-Choice $a 'Entertainment area' 66
    $w.Marquee=New-Choice $a 'Bar 1 - Marquee' 105
    $w.Neon=New-Choice $a 'Bar 2 - Neon' 144
    $null=New-Label $a 'In the Hue phone app, open Settings > Entertainment areas on this bridge. Save an area with both Play bars, then click Refresh areas here. A Hue room such as DDR must also be added as an Entertainment area.' 14 183 544 99
    $w.Area.Add_SelectedIndexChanged({
        $w.Marquee.Items.Clear();$w.Neon.Items.Clear()
        if (!$w.Area.SelectedItem) {return}
        $skip=[pscustomobject]@{Text='None (single-bar setup)';Member='';Label='Neon'}
        $null=$w.Neon.Items.Add($skip);$w.Neon.SelectedIndex=0
        foreach ($channel in @(Get-AreaChannels $w.Area.SelectedItem.Area $w.Services $w.Devices $w.Lights)) {
            if (!$channel.Member) {continue}
            $null=$w.Marquee.Items.Add($channel);$null=$w.Neon.Items.Add($channel)
            if ($channel.Member -eq $settings.Marquee) {$w.Marquee.SelectedItem=$channel}
            if ($channel.Member -eq $settings.Neon) {$w.Neon.SelectedItem=$channel}
        }
        if ($w.Marquee.SelectedIndex -lt 0 -and $w.Marquee.Items.Count) {$w.Marquee.SelectedIndex=0}
    })
    New-Button $a 'Refresh areas' 166 18 136 {
        try {
            $bridge=if($w.Pairing){$w.Pairing}else{Read-Pairing}
            if ($bridge.Address -ne $w.Address.Text.Trim()) {throw 'Pair the bridge at the new IP before discovery.'}
            $areas=@((Invoke-Bridge $bridge '/clip/v2/resource/entertainment_configuration').data | Where-Object { $_.id })
            $w.Area.Items.Clear();$w.Marquee.Items.Clear();$w.Neon.Items.Clear()
            if (!$areas.Count) {
                throw "Bridge $($bridge.Address) returned no Entertainment areas. In the Hue phone app, open Settings > Entertainment areas on this bridge."
            }
            $w.Services=@();$w.Devices=@();$w.Lights=@()
            $lookupFailed=$false
            try {
                $w.Services=(Invoke-Bridge $bridge '/clip/v2/resource/entertainment').data
                $w.Devices=(Invoke-Bridge $bridge '/clip/v2/resource/device').data
                $w.Lights=(Invoke-Bridge $bridge '/clip/v2/resource/light').data
            } catch { $lookupFailed=$true }
            foreach ($area in $areas) {
                $name=if($area.metadata.name){$area.metadata.name}else{$area.id}
                $entry=[pscustomobject]@{Area=$area;Text=$name}
                $null=$w.Area.Items.Add($entry)
                if ($area.id -eq $settings.Area) {$w.Area.SelectedItem=$entry}
            }
            if (!$w.Area.Items.Count) {throw 'Create an Entertainment area in the Hue app, then click Refresh areas again.'}
            if ($w.Area.SelectedIndex -lt 0) {$w.Area.SelectedIndex=0}
            $bridgeStatus.Text="Bridge $($bridge.Address): $($areas.Count) Entertainment area(s) found"
            if ($lookupFailed) { $bridgeStatus.Text += ' | Some light names unavailable' }
        } catch {Show-Error $_}
    }
    New-Button $dialog 'Save setup' 493 359 110 {
        try {
            if ($w.Game.Text -notmatch '^[a-zA-Z0-9_]+$') {throw 'Enter a MAME game short name, such as ddr3mk.'}
            if ($w.Host.Text.Trim() -notmatch '^[a-zA-Z0-9.:-]+$') {throw 'Enter a MAME host name or IP address.'}
            $area=$w.Area.SelectedItem
            $bar1=$w.Marquee.SelectedItem
            $bar2=$w.Neon.SelectedItem
            if ($area -and (!$bar1 -or $bar1.Member -eq $bar2.Member -or
                @($area.Area.channels).Count -ne (1+[int][bool]$bar2.Member))) {
                throw 'Assign a different bar to each role and include every channel in this dedicated area.'
            }
            if ($w.Pairing) {
                if ($w.Pairing.Address -ne $w.Address.Text.Trim()) {throw 'The Bridge IP changed after pairing. Pair again.'}
                [IO.Directory]::CreateDirectory($pcDir) | Out-Null
                @{
                    Pin=$w.Pairing.Pin
                    App=ConvertTo-SecureString $w.Pairing.App -AsPlainText -Force
                    Client=ConvertTo-SecureString $w.Pairing.Client -AsPlainText -Force
                } | Export-Clixml -LiteralPath $keyPath
                if (!$area) {$settings.Area='';$settings.Marquee='';$settings.Neon=''}
            } elseif ($settings.Address -and $settings.Address -ne $w.Address.Text.Trim()) {
                throw 'Pair the bridge at the new IP before saving.'
            }
            $settings.Exe=$w.Exe.Text.Trim();$settings.Game=$w.Game.Text
            $settings.Host=$w.Host.Text.Trim();$settings.Overlay=$w.Overlay.Checked
            $settings.Address=$w.Address.Text.Trim();$settings.Library=$w.Library.Text.Trim()
            if ($area) {
                $settings.Area=$area.Area.id;$settings.Marquee=$bar1.Member;$settings.Neon=[string]$bar2.Member
                $settings.MarqueeName=$bar1.Label;$settings.NeonName=$bar2.Label
            }
            Save-PC
            $feed.Dispose()
            $w.Dialog.Close()
        } catch {Show-Error $_}
    }
    $dialog.ShowDialog($form) | Out-Null
    $dialog.Dispose();$script:w=$null
}

function Open-Mappings {
    $dialog=[Windows.Forms.Form]::new()
    $dialog.Text='Lighting mappings';$dialog.ClientSize=[Drawing.Size]::new(599,538)
    $dialog.Font=$form.Font;$dialog.StartPosition='CenterParent';$dialog.FormBorderStyle='FixedDialog'
    $script:edit=@{Dialog=$dialog;Fields=@{}}
    $labels=[ordered]@{
        H1='Halogen 1';H2='Halogen 2';Woofer='Neon woofer';Top='Neon top';White='Warm white hex';
        Half='One halogen (%)';Full='Both halogens (%)';WColor='Woofer color hex';WLevel='Woofer level (%)';
        TColor='Top color hex';TLevel='Top level (%)'
    }
    $y=12
    foreach ($key in $labels.Keys) {
        $field=New-Field $dialog $labels[$key] $mapping[$key] $y
        if ($key -in 'H1','H2','Woofer','Top') {
            $field.AutoCompleteMode='Suggest';$field.AutoCompleteSource='CustomSource'
            $field.AutoCompleteCustomSource.AddRange([string[]](@($feed.Values.Keys) + @($localFeed.Values.Keys)))
        }
        $edit.Fields[$key]=$field
        $y+=34
    }
    $edit.Mode=New-Choice $dialog 'Neon overlap' $y
    $edit.Mode.DisplayMember=''
    $edit.Mode.Items.AddRange(@('Blend','Woofer priority','Top priority','Shared color'))
    $edit.Mode.SelectedItem=$mapping.Mode
    $null=New-Label $dialog 'Use + for any of several outputs. Use ; for a fallback when the preferred output name is absent. Blank disables the signal.' 14 429 555 58
    New-Button $dialog 'Save mappings' 435 496 136 {
        try {
            $updated=[ordered]@{}
            foreach ($key in $mapping.Keys) {
                if ($key -eq 'Mode') {$updated[$key]=[string]$edit.Mode.SelectedItem;continue}
                $value=$edit.Fields[$key].Text.Trim()
                if ($key -in 'White','WColor','TColor' -and $value -notmatch '^#[0-9a-fA-F]{6}$') {
                    throw 'Use six-digit hex colors, such as #FFC894.'
                }
                if ($key -in 'Half','Full','WLevel','TLevel') {
                    if ($value -notmatch '^\d{1,3}$' -or [int]$value -gt 100) {throw 'Enter brightness between 0 and 100.'}
                    $value=[int]$value
                }
                $updated[$key]=$value
            }
            if ($updated.Half -gt $updated.Full) {throw 'One halogen must be at or below the level for both.'}
            Write-Settings $updated $profilePath
            foreach ($key in $updated.Keys) {$mapping[$key]=$updated[$key]}
            $edit.Dialog.Close()
        } catch {Show-Error $_}
    }
    $dialog.ShowDialog($form) | Out-Null
    $dialog.Dispose();$script:edit=$null
}
New-Button $form 'Launch MAME' 14 14 130 {
    try {
        if ($script:gameProcess -and !$script:gameProcess.Process.HasExited) {throw 'MAME is already launched.'}
        if (!(Test-Path -LiteralPath $settings.Exe -PathType Leaf)) {throw 'Select mame.exe in Setup.'}
        $selectedGame=if($gamePicker.SelectedItem.Id){$gamePicker.SelectedItem.Id}else{$settings.Game}
        if ($selectedGame -notmatch '^[a-zA-Z0-9_]+$') {throw 'Check the game short name in Setup.'}
        $localFeed.Values.Clear()
        $script:lastSnapshot=[DateTime]::MinValue
        $script:demo=$false
        $script:gameProcess=[MameGame]::new($settings.Exe,$selectedGame,(Join-Path $PSScriptRoot 'Snapshot.lua'),$settings.Overlay)
        $script:launchedGame=$selectedGame
    } catch {Show-Error $_}
}
New-Button $form 'Start Hue' 153 14 104 {
    try {Start-Stream} catch {
        $streamStatus.Text='Entertainment: start failed'
        Show-Error $_
    }
}
New-Button $form 'Stop Hue' 266 14 104 { Stop-Stream }
New-Button $form 'Demo' 379 14 88 {
    if ($script:transport) { [Windows.Forms.MessageBox]::Show('Stop Hue before running Demo.') | Out-Null; return }
    $script:demo=!$script:demo
    $script:demoStarted=[DateTime]::UtcNow
}
New-Button $form 'Mappings' 476 14 108 { Open-Mappings }
New-Button $form 'Setup' 593 14 92 {
    Open-Setup
    if (Test-Path -LiteralPath $settings.Exe -PathType Leaf) {
        try {Refresh-Games} catch {Show-Error $_}
    }
}
New-Button $form 'Check lights' 694 14 130 {
    try {
        $bridge=Read-Pairing
        $devices=(Invoke-Bridge $bridge '/clip/v2/resource/entertainment').data
        $links=(Invoke-Bridge $bridge '/clip/v2/resource/zigbee_connectivity').data
        $texts=@()
        foreach ($role in 'Marquee','Neon') {
            $rid=$settings[$role]
            $name=$settings[$role+'Name']
            if (!$rid) { $texts+="$role unassigned"; continue }
            $device=$devices | Where-Object id -EQ $rid | Select-Object -First 1
            $status=($links | Where-Object {$_.owner.rid -eq $device.owner.rid} | Select-Object -First 1).status
            if (!$status) {$status='unavailable'}
            $texts+="$name $status"
        }
        $bridgeStatus.Text='Bridge: authenticated | '+($texts -join ' | ')
    } catch { $bridgeStatus.Text="Bridge: check failed. $($_.Exception.Message)" }
}
$demoFeed=[MameFeed]::new()
$emptyValues=[Collections.Generic.Dictionary[string,int]]::new()
$timer.Add_Tick({
    try {
        $now=[DateTime]::UtcNow
        if ($script:gameProcess -and !$script:gameProcess.Process.HasExited) {
            $line=''
            while ($script:gameProcess.Output.TryDequeue([ref]$line)) {
                $localFeed.Line($line)
                $script:lastSnapshot=$now
            }
            $valid=($now-$script:lastSnapshot).TotalSeconds -lt 1
            $values=if($valid){,$localFeed.Values}else{,$emptyValues}
            $mameStatus.Text=if($valid){"MAME: $script:launchedGame snapshot active"}else{'MAME: waiting for local snapshots (check game and Lua support)'}
        } else {
            if ($script:gameProcess) {
                $script:gameProcess.Process.Dispose()
                $script:gameProcess=$null
                $localFeed.Values.Clear()
                $feed.Dispose()
            }
            $feed.Poll($settings.Host)
            $values=$feed.Values
            $mameStatus.Text="MAME: $($feed.Status) | $($feed.Values.Count) outputs seen"
        }
        if ($script:demo) {
            $step=[int][Math]::Floor(($now-$script:demoStarted).TotalMilliseconds / 575)
            $demoFeed.Values['halogen 1']=$step -band 1
            $demoFeed.Values['halogen 2']=($step -shr 1) -band 1
            $demoFeed.Values['neon woofer']=($step+1) -band 1
            $demoFeed.Values['neon top']=($step -shr 2) -band 1
            foreach ($i in 0..1) {
                $demoFeed.Values["lamp$i"]=($step+$i) -band 1
                foreach ($j in 0..3) {
                    $dir=@('up','left','right','down')[$j]
                    $demoFeed.Values["foot $($i+1)p $dir"]=[int](($step+$i)%4 -eq $j)
                }
            }
            $values=$demoFeed.Values
            $mameStatus.Text='MAME: demo signals (virtual preview only)'
        }
        $colors=Get-BarColors $values $mapping
        if ($script:transport) {
            $rgbs=[int[][]]@($colors.Marquee,$colors.Neon)
            $frame=[MameFeed]::Frame($script:activeArea,$script:sequence,$script:channelIds,$rgbs)
            $script:transport.Send($frame)
            $script:sequence=($script:sequence+1)%256
        }
        if ($now -lt $script:nextStatus) {return}
        $script:nextStatus=$now.AddMilliseconds(75)
        foreach ($name in @($rows.Keys)) {
            if (!$values.ContainsKey($name)) {$signals.Items.Remove($rows[$name]);$rows.Remove($name)}
        }
        foreach ($name in @($values.Keys | Sort-Object)) {
            if (!$rows.ContainsKey($name)) {
                $item=$signals.Items.Add($name)
                $null=$item.SubItems.Add('')
                $rows[$name]=$item
            }
            $rows[$name].SubItems[1].Text=[string]$values[$name]
        }
        foreach ($name in $preview.Keys) {
            $color=if (!$values.ContainsKey($name)) {'#283449'} elseif ($values[$name]) {'#46E8BD'} else {'#485873'}
            foreach ($label in $preview[$name]) {
                $label.BackColor=[Drawing.ColorTranslator]::FromHtml($color)
                $label.ForeColor=if($values.ContainsKey($name) -and $values[$name]){[Drawing.Color]::Black}else{[Drawing.Color]::White}
            }
        }
        $rgbList=@($colors.Marquee,$colors.Neon)
        foreach ($i in 0..1) {
            $rgb=$rgbList[$i]
            $barLabels[$i].BackColor=[Drawing.Color]::FromArgb($rgb[0],$rgb[1],$rgb[2])
            $barLabels[$i].ForeColor=if(($rgb[0]*.3+$rgb[1]*.59+$rgb[2]*.11) -gt 145){[Drawing.Color]::Black}else{[Drawing.Color]::White}
            $state=if(!$script:transport){'preview'}elseif($i -ge $script:channelIds.Count){'unassigned'}else{"sending to channel $($script:channelIds[$i])"}
            $name=$script:barNames[$i]
            if (!$name) {$name=@('Marquee','Neon')[$i]}
            $barLabels[$i].Text="$name - $state"
            if (!$i) {$barLabels[$i].Text += " ($($colors.Level)%)"}
        }
    } catch {
        $failure=$_.Exception.Message
        Stop-Stream
        $streamStatus.Text="Controller error: $failure"
    }
})
$form.Add_Shown({
    $timer.Start()
    if ($SmokeTest) {return}
    if (!(Test-Path -LiteralPath $pcPath)) {Open-Setup}
    if (Test-Path -LiteralPath $settings.Exe -PathType Leaf) {
        try {Refresh-Games} catch {Show-Error $_}
    }
})
$form.Add_FormClosing({$timer.Stop();Stop-Stream;$feed.Dispose();$localFeed.Dispose()})
if ($SmokeTest) {
    if ($TestGamePicker) {
        Refresh-Games
        if ($gamePicker.Items.Count -lt 2 -or $gamePicker.SelectedItem.Id -ne 'ddr3mk') {
            throw 'Installed game picker did not select the expected DDR set.'
        }
        $gamePicker.SelectedIndex=0
        $picked=$gamePicker.SelectedItem.Id
        Refresh-Games
        if (!$picked -or $gamePicker.SelectedItem.Id -ne $picked) {
            throw 'The game picker did not preserve its selection after refresh.'
        }
    }
    $demoFeed.Line("halogen 1 = 1")
    $single=Get-BarColors $demoFeed.Values $mapping
    $demoFeed.Line("halogen 2 = 1")
    $both=Get-BarColors $demoFeed.Values $mapping
    if ($single.Level -ne 50 -or $both.Level -ne 100) {throw 'Marquee brightness failed.'}
    $demoFeed.Line("DDR-OUTPUTS"+[char]9+"6e656f6e20746f70=1")
    if (!$demoFeed.Values['neon top']) {throw 'Snapshot decoding failed.'}
    $frame=[MameFeed]::Frame('15044962-c971-445f-b21f-b1bacca03c4f',255,[int[]](2,5),[int[][]]@(@(255,128,0),@(0,64,255)))
    if ($frame.Length -ne 66 -or $frame[11] -ne 255 -or $frame[52] -ne 2 -or $frame[59] -ne 5 -or $frame[63] -ne 64) {
        throw 'Two-channel Hue frame failed.'
    }
    $script:demo=$true
    $script:demoStarted=[DateTime]::UtcNow
    $closer=[Windows.Forms.Timer]::new()
    $closer.Interval=700
    $probe=[Windows.Forms.Timer]::new()
    $probe.Interval=180
    $script:checkedDialogs=$false
    $probe.Add_Tick({
        $probe.Stop()
        $dismiss=[Windows.Forms.Timer]::new()
        $dismiss.Interval=85
        $dismiss.Add_Tick({
            foreach ($window in @([Windows.Forms.Application]::OpenForms)) {
                if ($window -ne $form) {$window.Close()}
            }
        })
        $dismiss.Start()
        try { Open-Setup; Open-Mappings; $script:checkedDialogs=$true }
        finally {$dismiss.Stop();$dismiss.Dispose()}
    })
    $probe.Start()
    $closer.Add_Tick({$closer.Stop();$form.Close()})
    $closer.Start()
}
[Windows.Forms.Application]::Run($form)
if ($SmokeTest) {
    if ($streamStatus.Text -like 'Controller error:*' -or !$rows.Count -or !$script:checkedDialogs) {throw $streamStatus.Text}
    'GUI demo, mappings, snapshot decoding and Hue frame passed.'
}
