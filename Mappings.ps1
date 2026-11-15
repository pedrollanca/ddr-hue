function Get-ActiveSignal($Values,[string]$Mapping) {
    # Semicolon separates preferred names from legacy alternatives. + combines names in a tier.
    foreach ($tier in $Mapping.Split(';')) {
        $seen = $false
        $active = $false
        foreach ($part in $tier.Split('+')) {
            $name = $part.Trim()
            if ($Values.ContainsKey($name)) {
                $seen = $true
                $active = $active -or ($Values[$name] -ne 0)
            }
        }
        if ($seen) { return $active }
    }
    return $false
}
function Get-Rgb([string]$Hex,[int]$Percent) {
    $color = [Drawing.ColorTranslator]::FromHtml($Hex)
    foreach ($component in @($color.R,$color.G,$color.B)) { [int][Math]::Round($component * $Percent / 100.0) }
}
function Get-BarColors($Values,$Mapping) {
    $h1 = Get-ActiveSignal $Values $Mapping.H1
    $h2 = Get-ActiveSignal $Values $Mapping.H2
    $w = Get-ActiveSignal $Values $Mapping.Woofer
    $t = Get-ActiveSignal $Values $Mapping.Top
    $level = if ($h1 -and $h2) {$Mapping.Full} elseif ($h1 -or $h2) {$Mapping.Half} else {0}
    $marquee = [int[]](Get-Rgb $Mapping.White $level)
    $woo = [int[]](Get-Rgb $Mapping.WColor $Mapping.WLevel)
    $top = [int[]](Get-Rgb $Mapping.TColor $Mapping.TLevel)
    $neon = [int[]](0,0,0)
    if ($w -and $t) {
        $neon = switch ($Mapping.Mode) {
            'Woofer priority' { $woo }
            'Top priority' { $top }
            'Shared color' { $woo }
            default { for ($i=0;$i -lt 3;$i++) { [int][Math]::Round(($woo[$i]+$top[$i])/2) } }
        }
    } elseif ($w -or ($t -and $Mapping.Mode -eq 'Shared color')) { $neon = $woo }
    elseif ($t) { $neon = $top }
    [pscustomobject]@{ Marquee=$marquee; Neon=[int[]]$neon; Level=$level }
}
