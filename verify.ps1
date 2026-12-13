# Independent second simulator (no Python needed). Handles the Boyar-Peralta
# infix format only: "a + b" XOR, "a x b" AND, "a # b" XNOR. U0/S0 = MSB.
# Usage: powershell -File verify.ps1 <circuit.txt>
param([Parameter(Mandatory)][string]$Path)

function Mul([int]$a, [int]$b) {
    $r = 0
    while ($b) {
        if ($b -band 1) { $r = $r -bxor $a }
        $a = $a -shl 1
        if ($a -band 0x100) { $a = $a -bxor 0x11B }
        $b = $b -shr 1
    }
    $r
}
$box = foreach ($x in 0..255) {
    $inv = 0
    if ($x) { $inv = 1; foreach ($i in 1..254) { $inv = Mul $inv $x } }
    $y = 0x63
    foreach ($k in 0..4) { $y = $y -bxor ((($inv -shl $k) -bor ($inv -shr (8 - $k))) -band 0xFF) }
    $y
}
if ($box[0] -ne 0x63 -or $box[0x53] -ne 0xED -or $box[0xFF] -ne 0x16) { throw "S-box self-test failed" }

$gates = @()
$count = @{ '+' = 0; 'x' = 0; '#' = 0; '!' = 0 }
foreach ($line in Get-Content $Path) {
    if ($line -match '^\s*#') { continue }
    if ($line -cmatch '^\s*(\w+)\s*=\s*(\w+)\s+([+x#])\s+(\w+)\s*$') {
        $gates += , @($Matches[1], $Matches[2], $Matches[3], $Matches[4])
        $count[$Matches[3]]++
    } elseif ($line -cmatch '^\s*(\w+)\s*=\s*(XOR|XNOR|AND)\(\s*(\w+)\s*,\s*(\w+)\s*\)\s*$') {
        $op = @{ XOR = '+'; XNOR = '#'; AND = 'x' }[$Matches[2]]
        $gates += , @($Matches[1], $Matches[3], $op, $Matches[4])
        $count[$op]++
    } elseif ($line -cmatch '^\s*(\w+)\s*=\s*NOT\(\s*(\w+)\s*\)\s*$') {
        $gates += , @($Matches[1], $Matches[2], '!', $Matches[2])
        $count['!']++
    } elseif ($line -match '=') { throw "cannot parse: $line" }
}

$bad = 0
foreach ($x in 0..255) {
    $v = @{}
    foreach ($i in 0..7) { $v["U$i"] = ($x -shr (7 - $i)) -band 1 }
    foreach ($g in $gates) {
        if (-not $v.ContainsKey($g[1]) -or -not $v.ContainsKey($g[3])) { throw "use before define in $($g[0])" }
        if ($v.ContainsKey($g[0])) { throw "$($g[0]) assigned twice" }
        $a = $v[$g[1]]; $b = $v[$g[3]]
        $v[$g[0]] = switch -CaseSensitive ($g[2]) { '+' { $a -bxor $b } 'x' { $a -band $b } '#' { 1 -bxor $a -bxor $b } '!' { 1 -bxor $a } }
    }
    $y = 0
    foreach ($i in 0..7) { $y = $y -bor ($v["S$i"] -shl (7 - $i)) }
    if ($y -ne $box[$x]) { $bad++ }
}
"gates: $($gates.Count - $count['!']) + $($count['!']) NOT  (XOR $($count['+']), XNOR $($count['#']), AND $($count['x']))"
if ($bad) { "WRONG: $bad/256 inputs differ"; exit 1 }
"CORRECT: matches the AES S-box on all 256 inputs"
