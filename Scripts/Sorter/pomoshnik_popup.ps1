# ПОМОЩНИК — окошко справа внизу: «Пришёл новый скрипт — Запустить / Потом».
# Открывает сортировщик, когда из чата прилетел архив с RUN_*.bat.
# Проект и скрипты приходят через переменные POMOSHNIK_PROJECT и POMOSHNIK_BATS (через ;).
# Свой заголовок — POMOSHNIK_TITLE, своя надпись на кнопке — POMOSHNIK_BUTTON.
# Просто сообщение без кнопок запуска — POMOSHNIK_NOTE (само закроется через POMOSHNIK_SECONDS).
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$OutDir = Join-Path $Here 'out'
if (-not (Test-Path -LiteralPath $OutDir)) { New-Item -ItemType Directory -Path $OutDir | Out-Null }
$ErrorActionPreference = 'Stop'
trap {
    ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '  ОШИБКА ОКОШКА: ' + ($_ | Out-String)) |
        Out-File -LiteralPath (Join-Path $OutDir 'popup_log.txt') -Append -Encoding UTF8
    exit 1
}
((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '  окошко запущено: ' + $env:POMOSHNIK_BATS + $env:POMOSHNIK_NOTE) |
    Out-File -LiteralPath (Join-Path $OutDir 'popup_log.txt') -Append -Encoding UTF8
$IconFile = Join-Path $Here 'pomoshnik.ico'
$Project = $env:POMOSHNIK_PROJECT
$Bats = @(($env:POMOSHNIK_BATS -split ';') | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 4)
$Note = $env:POMOSHNIK_NOTE
if ($Bats.Count -eq 0 -and -not $Note) { exit }
$Seconds = 10
if ($env:POMOSHNIK_SECONDS -match '^\d+$') { $Seconds = [int]$env:POMOSHNIK_SECONDS }

$ColBack   = [System.Drawing.Color]::FromArgb(30, 27, 46)
$ColPanel  = [System.Drawing.Color]::FromArgb(44, 39, 66)
$ColAccent = [System.Drawing.Color]::FromArgb(124, 77, 255)
$ColHover  = [System.Drawing.Color]::FromArgb(150, 110, 255)
$ColDim    = [System.Drawing.Color]::FromArgb(170, 165, 195)

$W = 360
$H = 96 + 50 * $Bats.Count
if ($Note) { $H = 110 }
$Form = New-Object System.Windows.Forms.Form
$Form.Text = 'ПОМОЩНИК'
$Form.FormBorderStyle = 'FixedToolWindow'
$Form.ShowInTaskbar = $false
$Form.TopMost = $true
$Form.BackColor = $ColBack
$Form.ClientSize = New-Object System.Drawing.Size($W, $H)
$Form.StartPosition = 'Manual'
$area = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
$Form.Location = New-Object System.Drawing.Point(($area.Right - $Form.Width - 16), ($area.Bottom - $Form.Height - 16))
if (Test-Path -LiteralPath $IconFile) { $Form.Icon = New-Object System.Drawing.Icon($IconFile) }

$Label = New-Object System.Windows.Forms.Label
$Label.Text = $(if ($Bats.Count -eq 1) { 'Пришёл новый скрипт · ' } else { 'Пришли новые скрипты · ' }) + $Project
if ($env:POMOSHNIK_TITLE) { $Label.Text = $env:POMOSHNIK_TITLE }
$Label.Font = New-Object System.Drawing.Font('Segoe UI', 11, [System.Drawing.FontStyle]::Bold)
$Label.ForeColor = [System.Drawing.Color]::White
$Label.SetBounds(14, 12, ($W - 28), 26)
if ($Note) {
    $Label.Text = $Note
    $Label.SetBounds(14, 14, ($W - 28), 44)
}
$Form.Controls.Add($Label)

$y = 46
foreach ($bat in $Bats) {
    $b = New-Object System.Windows.Forms.Button
    $b.Text = 'Запустить  ' + [IO.Path]::GetFileName($bat)
    if ($env:POMOSHNIK_BUTTON) { $b.Text = $env:POMOSHNIK_BUTTON }
    $b.Tag = $bat
    $b.FlatStyle = 'Flat'
    $b.FlatAppearance.BorderSize = 0
    $b.FlatAppearance.MouseOverBackColor = $ColHover
    $b.BackColor = $ColAccent
    $b.ForeColor = [System.Drawing.Color]::White
    $b.Font = New-Object System.Drawing.Font('Segoe UI', 10)
    $b.Cursor = [System.Windows.Forms.Cursors]::Hand
    $b.SetBounds(14, $y, ($W - 28), 42)
    $b.Add_Click({
        $path = $this.Tag
        Start-Process -FilePath $path -WorkingDirectory (Split-Path -Parent $path)
        $Form.Close()
    })
    $Form.Controls.Add($b)
    $y += 50
}

$Later = New-Object System.Windows.Forms.Button
$Later.Text = $(if ($Note) { 'Ок' } else { 'Потом' })
$Later.FlatStyle = 'Flat'
$Later.FlatAppearance.BorderSize = 0
$Later.BackColor = $ColPanel
$Later.ForeColor = $ColDim
$Later.Font = New-Object System.Drawing.Font('Segoe UI', 9)
if ($Note) { $y = 64 }
$Later.SetBounds(14, $y, ($W - 28), 34)
$Later.Add_Click({ $Form.Close() })
$Form.Controls.Add($Later)

if ($Note) {
    $script:Timer = New-Object System.Windows.Forms.Timer
    $script:Timer.Interval = $Seconds * 1000
    $script:Timer.Add_Tick({ $script:Timer.Stop(); $Form.Close() })
    $script:Timer.Start()
}

$Form.Add_Shown({ $Form.Activate(); $Form.BringToFront() })
[void]$Form.ShowDialog()
((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + '  окошко закрыто') |
    Out-File -LiteralPath (Join-Path $OutDir 'popup_log.txt') -Append -Encoding UTF8
