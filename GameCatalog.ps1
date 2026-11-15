function Get-MameCatalog([string]$Executable) {
    $path=(Resolve-Path -LiteralPath $Executable -ErrorAction Stop).Path
    $folder=Split-Path -Path $path -Parent
    Push-Location -LiteralPath $folder
    try {
        $config=@(& $path -showconfig 2>$null)
        if ($LASTEXITCODE -ne 0) {throw 'MAME could not read its ROM paths.'}
        $line=$config | Select-String '^\s*rompath\s+(.+)$' | Select-Object -Last 1
        $romPath=if($line){$line.Matches[0].Groups[1].Value.Trim()}else{'roms'}
        $sets=[Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
        foreach ($entry in $romPath.Split(';')) {
            $root=[Environment]::ExpandEnvironmentVariables($entry.Trim().Trim('"'))
            if (!$root) {continue}
            if (![IO.Path]::IsPathRooted($root)) {$root=Join-Path $folder $root}
            foreach ($item in Get-ChildItem -LiteralPath $root -ErrorAction SilentlyContinue) {
                if ($item.PSIsContainer) {$name=$item.Name}
                elseif ($item.Extension -in '.zip','.7z') {$name=$item.BaseName}
                else {continue}
                if ($name -match '^[a-z0-9_]+$') {$null=$sets.Add($name)}
            }
        }
        if (!$sets.Count) {return}
        $catalog=@(& $path -listfull 2>$null)
        if ($LASTEXITCODE -ne 0) {throw 'MAME could not list its supported games.'}
        foreach ($game in $catalog) {
            if ($game -match '^(\w+)\s+"([^"]+)"\s*$') {
                $id=$Matches[1];$title=$Matches[2]
                if ($sets.Contains($id) -and $title -match '^(Dance Dance Revolution|Dancing Stage|DDRMAX)') {
                    [pscustomobject]@{Id=$id;Text="$title [$id]"}
                }
            }
        }
    } finally {Pop-Location}
}
