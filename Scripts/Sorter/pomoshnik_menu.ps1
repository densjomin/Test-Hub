# ПОМОЩНИК — меню для проектов Unreal (открывается ярлыком с рабочего стола).
# Экран 1: выбор проекта (он же становится активным для сортировщика).
# Экран 2: Скрипты / Собрать код / Что сломалось / Машина времени / Папка для нового чата /
#          Оживить Unreal / Почистить мусор / Что куда улетело.
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$SettingsFile = Join-Path $Here 'sorter_settings.txt'
$Sorter = Join-Path $Here 'sorter_01_main.py'
$OutDir = Join-Path $Here 'out'
$IconFile = Join-Path $Here 'pomoshnik.ico'

$ColBack   = [System.Drawing.Color]::FromArgb(30, 27, 46)
$ColPanel  = [System.Drawing.Color]::FromArgb(44, 39, 66)
$ColAccent = [System.Drawing.Color]::FromArgb(124, 77, 255)
$ColHover  = [System.Drawing.Color]::FromArgb(150, 110, 255)
$ColText   = [System.Drawing.Color]::White
$ColDim    = [System.Drawing.Color]::FromArgb(170, 165, 195)
$FontTitle = New-Object System.Drawing.Font('Segoe UI', 16, [System.Drawing.FontStyle]::Bold)
$FontBtn   = New-Object System.Drawing.Font('Segoe UI', 12)
$FontSmall = New-Object System.Drawing.Font('Segoe UI', 10)

function Read-Settings {
    $h = @{}
    if (Test-Path -LiteralPath $SettingsFile) {
        foreach ($l in Get-Content -LiteralPath $SettingsFile -Encoding UTF8) {
            $t = $l.Trim()
            if ($t -and -not $t.StartsWith('#') -and $t.Contains('=')) {
                $i = $t.IndexOf('=')
                $h[$t.Substring(0, $i).Trim().ToUpper()] = $t.Substring($i + 1).Trim().Trim('"')
            }
        }
    }
    return $h
}

function Get-Projects {
    $s = Read-Settings
    $list = @()
    foreach ($k in $s.Keys) {
        if ($k -match '^PROJECT_FILE(_(\d+))?$') {
            $order = 1
            if ($Matches[2]) { $order = [int]$Matches[2] }
            $file = $s[$k]
            if ($file -and (Test-Path -LiteralPath $file)) {
                $list += [pscustomobject]@{
                    Name  = [IO.Path]::GetFileNameWithoutExtension($file)
                    Dir   = Split-Path -Parent $file
                    Order = $order
                }
            }
        }
    }
    return @($list | Sort-Object Order)
}

function Run-Sorter([string[]]$Params) {
    $s = Read-Settings
    $py = $s['PYTHON']
    if (-not $py -or -not (Test-Path -LiteralPath $py)) {
        Set-Status 'Не нашла Python — запусти RUN_POMOSHNIK_INSTALL.bat ещё раз'
        return $false
    }
    $argList = @('"' + $Sorter + '"') + ($Params | ForEach-Object { '"' + $_ + '"' })
    $p = Start-Process -FilePath $py -ArgumentList $argList -WindowStyle Hidden -Wait -PassThru
    return ($p.ExitCode -eq 0)
}

# ---------------------------------------------------------------- окно
$Form = New-Object System.Windows.Forms.Form
$Form.Text = 'ПОМОЩНИК'
$Form.ClientSize = New-Object System.Drawing.Size(420, 620)
$Form.StartPosition = 'CenterScreen'
$Form.FormBorderStyle = 'FixedSingle'
$Form.MaximizeBox = $false
$Form.BackColor = $ColBack
$Form.ForeColor = $ColText
if (Test-Path -LiteralPath $IconFile) { $Form.Icon = New-Object System.Drawing.Icon($IconFile) }

$Title = New-Object System.Windows.Forms.Label
$Title.Font = $FontTitle
$Title.ForeColor = $ColText
$Title.AutoSize = $false
$Title.TextAlign = 'MiddleCenter'
$Title.SetBounds(20, 18, 380, 40)
$Form.Controls.Add($Title)

$Status = New-Object System.Windows.Forms.Label
$Status.Font = $FontSmall
$Status.ForeColor = $ColDim
$Status.AutoSize = $false
$Status.TextAlign = 'MiddleCenter'
$Status.SetBounds(20, 576, 380, 34)
$Form.Controls.Add($Status)

$Body = New-Object System.Windows.Forms.Panel
$Body.SetBounds(20, 70, 380, 500)
$Form.Controls.Add($Body)

function Set-Status([string]$text) { $Status.Text = $text; $Form.Refresh() }

function New-Button([string]$text, [int]$y, [scriptblock]$onClick, [bool]$small = $false) {
    $b = New-Object System.Windows.Forms.Button
    $b.Text = $text
    $b.FlatStyle = 'Flat'
    $b.FlatAppearance.BorderSize = 0
    $b.FlatAppearance.MouseOverBackColor = $ColHover
    $b.BackColor = $(if ($small) { $ColPanel } else { $ColAccent })
    $b.ForeColor = $ColText
    $b.Font = $(if ($small) { $FontSmall } else { $FontBtn })
    $b.Cursor = [System.Windows.Forms.Cursors]::Hand
    $h = $(if ($small) { 40 } else { 48 })
    $b.SetBounds(0, $y, 380, $h)
    $b.Add_Click($onClick)
    $Body.Controls.Add($b)
    return $b
}

function Clear-Body { $Body.Controls.Clear(); Set-Status '' }

# ---------------------------------------------------------------- экран 1: проекты
function Show-Projects {
    Clear-Body
    $Title.Text = 'Выбери проект'
    $projects = Get-Projects
    if ($projects.Count -eq 0) {
        Set-Status 'Проектов нет — запусти RUN_POMOSHNIK_INSTALL.bat'
        return
    }
    if ($projects.Count -eq 1) { Select-Project $projects[0]; return }
    $y = 0
    foreach ($p in $projects) {
        $b = New-Button $p.Name $y { Select-Project $this.Tag }
        $b.Tag = $p
        $y += 70
    }
}

function Select-Project($p) {
    $script:Current = $p
    Set-Status 'Секунду...'
    Run-Sorter @('activate', $p.Name) | Out-Null
    Show-Actions
}

# ---------------------------------------------------------------- экран 2: действия
function Show-Actions {
    Clear-Body
    $Title.Text = $script:Current.Name
    New-Button 'Скрипты'                0   { Show-Scripts } | Out-Null
    New-Button 'Собрать код'            56  { Do-Build } | Out-Null
    New-Button 'Что сломалось'          112 { Do-Crash } | Out-Null
    New-Button 'Машина времени'         168 { Show-TimeMachine } | Out-Null
    New-Button 'Папка для нового чата'  224 { Do-ChatFolder } | Out-Null
    New-Button 'Оживить Unreal'         280 { Do-Revive } | Out-Null
    New-Button 'Почистить мусор'        336 { Do-Clean } | Out-Null
    New-Button 'Что куда улетело'       392 { Do-Log } | Out-Null
    if (@(Get-Projects).Count -gt 1) {
        New-Button 'Сменить проект'     460 { Show-Projects } $true | Out-Null
    }
}

# ---------------------------------------------------------------- помощники проекта (Scripts\Tools)
function Tools-Dir { return (Join-Path $script:Current.Dir 'Scripts\Tools') }

function Run-Tool([string]$Name, [string[]]$Params = @()) {
    $s = Read-Settings
    $py = $s['PYTHON']
    $file = Join-Path (Tools-Dir) $Name
    if (-not $py -or -not (Test-Path -LiteralPath $py)) {
        Set-Status 'Не нашла Python — запусти RUN_POMOSHNIK_INSTALL.bat ещё раз'
        return -1
    }
    if (-not (Test-Path -LiteralPath $file)) {
        Set-Status 'Помощников нет — запусти RUN_POMOSHNIK_INSTALL.bat ещё раз'
        return -1
    }
    $argList = @('"' + $file + '"') + ($Params | ForEach-Object { '"' + $_ + '"' })
    $p = Start-Process -FilePath $py -ArgumentList $argList -WorkingDirectory (Tools-Dir) -WindowStyle Hidden -Wait -PassThru
    return $p.ExitCode
}

function Do-Build {
    $bat = Join-Path (Tools-Dir) 'RUN_BUILD.bat'
    if (-not (Test-Path -LiteralPath $bat)) { Set-Status 'Помощников нет — запусти RUN_POMOSHNIK_INSTALL.bat ещё раз'; return }
    $lock = Join-Path (Tools-Dir) 'out\build.lock'
    if ((Test-Path -LiteralPath $lock) -and ((Get-Date) - (Get-Item -LiteralPath $lock).LastWriteTime).TotalHours -lt 2) {
        Set-Status 'Сборка уже идёт в фоне — подожди'
        return
    }
    Start-Process -FilePath $bat -WorkingDirectory (Tools-Dir)
    Set-Status 'Собираю — в конце выскочит листочек'
}

function Do-Crash {
    Set-Status 'Собираю листочек...'
    if ((Run-Tool 'tools_09_crash.py') -eq 0) { Set-Status 'Листочек в буфере — в чате Ctrl+V' }
}

# ---------------------------------------------------------------- экран: машина времени
function Show-TimeMachine {
    Clear-Body
    $Title.Text = $script:Current.Name + ' · машина времени'
    New-Button 'Что поменялось'            0   { Do-Changes } | Out-Null
    New-Button 'Откатить последний архив'  56  { Do-Undo } | Out-Null
    New-Button 'Назад'                     130 { Show-Actions } $true | Out-Null
}

function Do-Changes {
    Set-Status 'Смотрю копилку...'
    if ((Run-Tool 'tools_08_history.py' @('changes')) -eq 0) { Set-Status 'Листочек в буфере — в чате Ctrl+V' }
}

function Do-Undo {
    Set-Status 'Секунду...'
    $code = Run-Tool 'tools_08_history.py' @('preview')
    if ($code -lt 0) { return }
    $prev = Join-Path (Tools-Dir) 'out\undo_preview.txt'
    $text = ''
    if (Test-Path -LiteralPath $prev) { $text = (Get-Content -LiteralPath $prev -Raw -Encoding UTF8).Trim() }
    if ($code -ne 0) { Set-Status $text; return }
    Set-Status ''
    $ans = [System.Windows.Forms.MessageBox]::Show($Form, $text, 'Машина времени', 'YesNo', 'Question')
    if ($ans -ne [System.Windows.Forms.DialogResult]::Yes) { return }
    Set-Status 'Откатываю...'
    if ((Run-Tool 'tools_08_history.py' @('undo')) -eq 0) { Set-Status 'Откатила' } else { Set-Status 'Не всё откатилось — глянь листочек' }
}

function Do-ChatFolder {
    Set-Status 'Собираю свежую папку...'
    Run-Sorter @('pack', $script:Current.Name) | Out-Null
    $dir = Join-Path $script:Current.Dir 'ДЛЯ_ЧАТА'
    if (Test-Path -LiteralPath $dir) { Invoke-Item -LiteralPath $dir }
    $msgFile = Join-Path $OutDir ('first_message_' + $script:Current.Name + '.txt')
    $msg = ''
    if (Test-Path -LiteralPath $msgFile) { $msg = (Get-Content -LiteralPath $msgFile -Raw -Encoding UTF8) }
    if ($msg -and $msg.Trim()) {
        Set-Clipboard -Value $msg.Trim()
        Set-Status 'Первое сообщение в буфере — в чате Ctrl+V'
    } else {
        Set-Status 'Папка открыта'
    }
}

function Do-Revive {
    $names = @('UnrealEditor', 'UnrealEditor-Cmd', 'ShaderCompileWorker')
    $procs = @(Get-Process -Name $names -ErrorAction SilentlyContinue)
    if ($procs.Count -eq 0) { Set-Status 'Unreal и так не запущен'; return }
    $procs | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
    if (@(Get-Process -Name 'UnrealEditor' -ErrorAction SilentlyContinue).Count -eq 0) {
        Set-Status 'Unreal закрыт — можно работать дальше'
    } else {
        Set-Status 'Unreal не закрывается — перезагрузи комп'
    }
}

function Do-Clean {
    Set-Status 'Чищу...'
    Run-Sorter @('clean', $script:Current.Name) | Out-Null
    $rep = Join-Path $OutDir 'clean_report.txt'
    if (Test-Path -LiteralPath $rep) { Start-Process notepad -ArgumentList ('"' + $rep + '"') }
    Set-Status ''
}

function Do-Log {
    Run-Sorter @('status') | Out-Null
    $rep = Join-Path $OutDir 'sorter_status.txt'
    if (Test-Path -LiteralPath $rep) { Start-Process notepad -ArgumentList ('"' + $rep + '"') }
}

# ---------------------------------------------------------------- экран 3: скрипты
function Show-Scripts {
    Clear-Body
    $Title.Text = $script:Current.Name + ' · скрипты'
    $root = Join-Path $script:Current.Dir 'Scripts'
    $bats = @()
    if (Test-Path -LiteralPath $root) {
        $bats = @(Get-ChildItem -LiteralPath $root -Recurse -Filter 'RUN_*.bat' -File -ErrorAction SilentlyContinue |
                  Where-Object { $_.DirectoryName -notmatch '\\Scripts\\(Sorter|Tools)(\\|$)' } |
                  Sort-Object LastWriteTime -Descending)
    }
    $list = New-Object System.Windows.Forms.ListBox
    $list.Font = $FontSmall
    $list.BackColor = $ColPanel
    $list.ForeColor = $ColText
    $list.BorderStyle = 'None'
    $list.ItemHeight = 22
    $list.SetBounds(0, 0, 380, 300)
    foreach ($b in $bats) {
        [void]$list.Items.Add(('{0}   ·   {1}' -f $b.Name, $b.Directory.Name))
    }
    if ($bats.Count -gt 0) { $list.SelectedIndex = 0 } else { Set-Status 'Скриптов пока нет' }
    $Body.Controls.Add($list)
    $script:Bats = $bats
    $script:List = $list
    $run = { Run-Selected }
    $list.Add_DoubleClick($run)
    New-Button 'Запустить' 312 $run | Out-Null
    New-Button 'Назад' 380 { Show-Actions } $true | Out-Null
}

function Run-Selected {
    $i = $script:List.SelectedIndex
    if ($i -lt 0) { return }
    $bat = $script:Bats[$i]
    Start-Process -FilePath $bat.FullName -WorkingDirectory $bat.DirectoryName
    Set-Status ('Запущен ' + $bat.Name)
}

Show-Projects
[void]$Form.ShowDialog()
