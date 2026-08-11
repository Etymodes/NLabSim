[CmdletBinding()]
param(
    [string]$RepoDirectory = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'NLabSim'),
    [switch]$PushInitialCommit,
    [switch]$Launch
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$RepositoryUrl = 'git@github.com:Etymodes/NLabSim.git'
$InitialCommitSubject = 'feat: initialize NLabSim Qt desktop app'
$TrackedPayloadRoots = @('.gitignore', '.gitattributes', 'README.md', 'NLabSim_MEMORY.md', 'pyproject.toml', 'nlabsim', 'tests', 'scripts')
$LegacyBootstrapTrees = @(
    # v0.1.5: Augusta created this root commit before the Python -c probe failed.
    '5191bd2bc091680450dbacbc8847b2ccf7e4747f'
)

function Assert-NativeArguments {
    param(
        [string[]]$Arguments
    )
    foreach ($Argument in $Arguments) {
        if ($Argument.Contains('"')) {
            throw 'Native arguments containing literal double quotes are not supported; use a script file or a quote-free argument.'
        }
    }
}

function Invoke-Native {
    param(
        [Parameter(Mandatory, Position = 0)]
        [string]$Program,
        [Parameter(Position = 1, ValueFromRemainingArguments)]
        [string[]]$Arguments
    )
    Assert-NativeArguments -Arguments $Arguments
    $PreviousErrorActionPreference = $ErrorActionPreference
    try {
        # Windows PowerShell 5.1 turns native stderr into ErrorRecord objects.
        # Let the exit code below decide success instead of the script-level Stop policy.
        $ErrorActionPreference = 'Continue'
        & $Program @Arguments
        $ExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $PreviousErrorActionPreference
    }
    if ($ExitCode -ne 0) {
        throw "$Program failed with exit code $ExitCode."
    }
}

function Invoke-NativeText {
    param(
        [Parameter(Mandatory, Position = 0)]
        [string]$Program,
        [Parameter(Position = 1, ValueFromRemainingArguments)]
        [string[]]$Arguments
    )
    Assert-NativeArguments -Arguments $Arguments
    $PreviousErrorActionPreference = $ErrorActionPreference
    try {
        $ErrorActionPreference = 'Continue'
        $Output = @(& $Program @Arguments)
        $ExitCode = $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $PreviousErrorActionPreference
    }
    if ($ExitCode -ne 0) {
        throw "$Program failed with exit code $ExitCode."
    }
    # Normalize captured stdout so later parsing is identical on Windows and Unix.
    return ($Output -join "`n").Trim()
}

function Invoke-NetworkNative {
    param(
        [Parameter(Mandatory, Position = 0)]
        [string]$Program,
        [Parameter(Position = 1, ValueFromRemainingArguments)]
        [string[]]$Arguments
    )
    for ($Attempt = 1; $Attempt -le 3; $Attempt++) {
        try {
            Invoke-Native -Program $Program -Arguments $Arguments
            return
        }
        catch {
            if ($Attempt -eq 3) {
                throw
            }
            Write-Warning "$Program network attempt $Attempt failed; retrying."
            Start-Sleep -Seconds (2 * $Attempt)
        }
    }
}

function Invoke-NetworkNativeText {
    param(
        [Parameter(Mandatory, Position = 0)]
        [string]$Program,
        [Parameter(Position = 1, ValueFromRemainingArguments)]
        [string[]]$Arguments
    )
    for ($Attempt = 1; $Attempt -le 3; $Attempt++) {
        try {
            return Invoke-NativeText -Program $Program -Arguments $Arguments
        }
        catch {
            if ($Attempt -eq 3) {
                throw
            }
            Write-Warning "$Program network attempt $Attempt failed; retrying."
            Start-Sleep -Seconds (2 * $Attempt)
        }
    }
}

function Test-PartialPayload {
    param(
        [Parameter(Mandatory)]
        [string]$RepositoryDirectory,
        [Parameter(Mandatory)]
        [string]$SourceDirectory
    )
    $AllowedTopLevelNames = @(
        Get-ChildItem -LiteralPath $SourceDirectory -Force |
            Where-Object { $_.Name -ne 'payload' } |
            ForEach-Object { $_.Name }
    )
    $RepositoryEntries = @(
        Get-ChildItem -LiteralPath $RepositoryDirectory -Force |
            Where-Object { $_.Name -ne '.git' }
    )
    foreach ($Entry in $RepositoryEntries) {
        if ($AllowedTopLevelNames -notcontains $Entry.Name) {
            return $false
        }
    }

    $GitDirectoryPrefix = (Join-Path $RepositoryDirectory '.git') + [IO.Path]::DirectorySeparatorChar
    $RepositoryFiles = @(
        Get-ChildItem -LiteralPath $RepositoryDirectory -Recurse -Force -File |
            Where-Object { -not $_.FullName.StartsWith($GitDirectoryPrefix, [StringComparison]::OrdinalIgnoreCase) }
    )
    foreach ($File in $RepositoryFiles) {
        if (($File.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            return $false
        }
        $RelativePath = $File.FullName.Substring($RepositoryDirectory.Length).TrimStart([char[]]@('\', '/'))
        $SourceFile = Join-Path $SourceDirectory $RelativePath
        if (-not (Test-Path -LiteralPath $SourceFile -PathType Leaf)) {
            return $false
        }
        $ExistingHash = (Get-FileHash -LiteralPath $File.FullName -Algorithm SHA256).Hash
        $SourceHash = (Get-FileHash -LiteralPath $SourceFile -Algorithm SHA256).Hash
        if ($ExistingHash -ne $SourceHash) {
            return $false
        }
    }
    return $true
}

function Test-TrackedPayload {
    param(
        [Parameter(Mandatory)]
        [string]$RepositoryDirectory,
        [Parameter(Mandatory)]
        [string]$SourceDirectory,
        [Parameter(Mandatory)]
        [string[]]$TrackedRoots
    )
    $SourceGit = Join-Path $SourceDirectory '.git'
    if (Test-Path -LiteralPath $SourceGit) {
        $ExpectedText = Invoke-NativeText -Program 'git.exe' -Arguments (@('-C', $SourceDirectory, 'ls-files', '--') + $TrackedRoots)
        $ExpectedRelativePaths = @(
            $ExpectedText -split '\r?\n' |
                Where-Object { $_ } |
                Sort-Object -Unique
        )
    } else {
        $ExpectedFiles = @()
        foreach ($Root in $TrackedRoots) {
            $SourcePath = Join-Path $SourceDirectory $Root
            if (Test-Path -LiteralPath $SourcePath -PathType Leaf) {
                $ExpectedFiles += Get-Item -LiteralPath $SourcePath
            } elseif (Test-Path -LiteralPath $SourcePath -PathType Container) {
                $ExpectedFiles += Get-ChildItem -LiteralPath $SourcePath -Recurse -Force -File
            } else {
                return $false
            }
        }
        $ExpectedRelativePaths = @(
            $ExpectedFiles |
                ForEach-Object {
                    $_.FullName.Substring($SourceDirectory.Length).TrimStart([char[]]@('\', '/')).Replace('\', '/')
                } |
                Sort-Object -Unique
        )
    }
    if ($ExpectedRelativePaths.Count -eq 0) {
        return $false
    }
    $TrackedText = Invoke-NativeText -Program 'git.exe' -Arguments @('-C', $RepositoryDirectory, 'ls-files')
    $TrackedRelativePaths = @(
        $TrackedText -split '\r?\n' |
            Where-Object { $_ } |
            Sort-Object -Unique
    )
    if ($ExpectedRelativePaths.Count -ne $TrackedRelativePaths.Count) {
        return $false
    }
    for ($Index = 0; $Index -lt $ExpectedRelativePaths.Count; $Index++) {
        if ($ExpectedRelativePaths[$Index] -ne $TrackedRelativePaths[$Index]) {
            return $false
        }
        $RelativePath = $ExpectedRelativePaths[$Index]
        $SourceFile = Join-Path $SourceDirectory $RelativePath
        $RepositoryFile = Join-Path $RepositoryDirectory $RelativePath
        if (-not (Test-Path -LiteralPath $SourceFile -PathType Leaf)) {
            return $false
        }
        if (-not (Test-Path -LiteralPath $RepositoryFile -PathType Leaf)) {
            return $false
        }
        if ((Get-FileHash -LiteralPath $SourceFile -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $RepositoryFile -Algorithm SHA256).Hash) {
            return $false
        }
    }
    return $true
}

function Copy-TrackedPayload {
    param(
        [Parameter(Mandatory)]
        [string]$RepositoryDirectory,
        [Parameter(Mandatory)]
        [string]$SourceDirectory,
        [Parameter(Mandatory)]
        [string[]]$TrackedRoots
    )
    $SourceGit = Join-Path $SourceDirectory '.git'
    if (Test-Path -LiteralPath $SourceGit) {
        $RelativePathText = Invoke-NativeText -Program 'git.exe' -Arguments (@('-C', $SourceDirectory, 'ls-files', '--') + $TrackedRoots)
        $RelativePaths = @($RelativePathText -split '\r?\n' | Where-Object { $_ })
    } else {
        $Files = @()
        foreach ($Root in $TrackedRoots) {
            $SourcePath = Join-Path $SourceDirectory $Root
            if (Test-Path -LiteralPath $SourcePath -PathType Leaf) {
                $Files += Get-Item -LiteralPath $SourcePath
            } elseif (Test-Path -LiteralPath $SourcePath -PathType Container) {
                $Files += Get-ChildItem -LiteralPath $SourcePath -Recurse -Force -File
            } else {
                throw "Tracked payload root was not found: $Root"
            }
        }
        $RelativePaths = @(
            $Files |
                ForEach-Object {
                    $_.FullName.Substring($SourceDirectory.Length).TrimStart([char[]]@('\', '/')).Replace('\', '/')
                }
        )
    }
    foreach ($RelativePath in $RelativePaths) {
        $SourceFile = Join-Path $SourceDirectory $RelativePath
        $DestinationFile = Join-Path $RepositoryDirectory $RelativePath
        New-Item -ItemType Directory -Path (Split-Path -Parent $DestinationFile) -Force | Out-Null
        Copy-Item -LiteralPath $SourceFile -Destination $DestinationFile -Force
    }
}

if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) {
    throw 'Git was not found. Install Git for Windows first.'
}

$PayloadCandidate = Join-Path $PSScriptRoot 'payload'
$PayloadDirectory = $PayloadCandidate
if (-not (Test-Path -LiteralPath $PayloadCandidate -PathType Container)) {
    $PayloadDirectory = Split-Path -Parent $PSScriptRoot
}
if (-not (Test-Path -LiteralPath (Join-Path $PayloadDirectory 'pyproject.toml') -PathType Leaf)) {
    throw "NLabSim source payload was not found: $PayloadDirectory"
}

$PythonLauncher = $null
$PythonPrefix = @()
if (Get-Command py.exe -ErrorAction SilentlyContinue) {
    $PythonLauncher = 'py.exe'
    $PythonPrefix = @('-3')
} elseif (Get-Command python.exe -ErrorAction SilentlyContinue) {
    $PythonLauncher = 'python.exe'
}
if (-not $PythonLauncher) {
    throw 'Python 3.11 or newer was not found.'
}
$PythonVersionText = Invoke-NativeText -Program $PythonLauncher -Arguments @($PythonPrefix + @('--version'))
$PythonVersionMatch = [regex]::Match($PythonVersionText, '^Python\s+([0-9]+\.[0-9]+(?:\.[0-9]+)?)')
if (-not $PythonVersionMatch.Success) {
    throw "Unable to parse the Python version: $PythonVersionText"
}
$PythonVersion = [Version]$PythonVersionMatch.Groups[1].Value
if ($PythonVersion -lt [Version]'3.11') {
    throw "Python 3.11 or newer is required; found $PythonVersionText."
}
Write-Output "PYTHON_VERSION=$PythonVersion"

$RepoDirectory = [IO.Path]::GetFullPath($RepoDirectory)
$PayloadDirectory = [IO.Path]::GetFullPath($PayloadDirectory)
$RepoParent = Split-Path -Parent $RepoDirectory
New-Item -ItemType Directory -Path $RepoParent -Force | Out-Null
$RepoGit = Join-Path $RepoDirectory '.git'
if (-not (Test-Path -LiteralPath $RepoGit -PathType Container)) {
    if (Test-Path -LiteralPath $RepoDirectory) {
        if (@(Get-ChildItem -LiteralPath $RepoDirectory -Force).Count -gt 0) {
            throw "The target exists and is not empty: $RepoDirectory"
        }
    }
    Invoke-NetworkNative -Program 'git.exe' -Arguments @('clone', $RepositoryUrl, $RepoDirectory)
}
if (-not (Test-Path -LiteralPath $RepoGit -PathType Container)) {
    throw "The local Git repository was not created: $RepoDirectory"
}

$ActualRemote = Invoke-NativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'remote', 'get-url', 'origin')
$AcceptedRemotes = @(
    'https://github.com/Etymodes/NLabSim.git',
    $RepositoryUrl
)
if ($AcceptedRemotes -notcontains $ActualRemote.TrimEnd('/')) {
    throw "origin is not Etymodes/NLabSim: $ActualRemote"
}
if ($ActualRemote.TrimEnd('/') -ne $RepositoryUrl) {
    Invoke-Native -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'remote', 'set-url', 'origin', $RepositoryUrl)
}

$StatusText = Invoke-NativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'status', '--porcelain=v2', '--branch')
$StatusLines = @($StatusText -split '\r?\n')
$BranchOidLines = @($StatusLines | Where-Object { $_.StartsWith('# branch.oid ') })
if ($BranchOidLines.Count -ne 1) {
    throw 'Unable to determine the local Git HEAD state from porcelain output.'
}
$HasLocalHead = $BranchOidLines[0] -ne '# branch.oid (initial)'
$DirtyLines = @(
    $StatusLines |
        Where-Object { $_ -and -not $_.StartsWith('# ') }
)

if (-not $HasLocalHead -and -not $PushInitialCommit) {
    throw 'Use -PushInitialCommit to authorize initialization of public remote main.'
}
if ($DirtyLines.Count -gt 0) {
    if ($HasLocalHead -or -not (Test-PartialPayload -RepositoryDirectory $RepoDirectory -SourceDirectory $PayloadDirectory)) {
        throw 'The NLabSim working tree has uncommitted changes. Setup stopped without overwriting them.'
    }
    Write-Output 'RESUME_PARTIAL_BOOTSTRAP=True'
}

$Initialized = $false
$PendingInitialPush = $false
if ($HasLocalHead) {
    $Branch = Invoke-NativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'branch', '--show-current')
    $Subject = Invoke-NativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'log', '-1', '--format=%s')
    $CommitCount = Invoke-NativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'rev-list', '--count', 'HEAD')
    $Tree = Invoke-NativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'show', '-s', '--format=%T', 'HEAD')
    $BootstrapMetadataMatches = $Branch -eq 'main' -and $Subject -eq $InitialCommitSubject -and $CommitCount -eq '1'
    $IsRecognizedBootstrap = $BootstrapMetadataMatches
    if ($IsRecognizedBootstrap) {
        $IsRecognizedBootstrap = Test-TrackedPayload -RepositoryDirectory $RepoDirectory -SourceDirectory $PayloadDirectory -TrackedRoots $TrackedPayloadRoots
    }
    $IsLegacyBootstrap = $BootstrapMetadataMatches -and $LegacyBootstrapTrees -contains $Tree
    $TrackedRemoteMain = Invoke-NativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'for-each-ref', '--format=%(objectname)', 'refs/remotes/origin/main')
    if ($IsLegacyBootstrap -and -not $IsRecognizedBootstrap) {
        if ($TrackedRemoteMain) {
            throw 'The v0.1.5 bootstrap commit already has an origin/main tracking ref; setup will not rewrite it.'
        }
        $LegacyRemoteMain = Invoke-NetworkNativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'ls-remote', '--heads', 'origin', 'main')
        if ($LegacyRemoteMain) {
            throw 'Remote main is no longer empty; setup will not amend the local v0.1.5 bootstrap commit.'
        }
        Copy-TrackedPayload -RepositoryDirectory $RepoDirectory -SourceDirectory $PayloadDirectory -TrackedRoots $TrackedPayloadRoots
        Invoke-Native -Program 'git.exe' -Arguments (@('-C', $RepoDirectory, 'add', '--all', '--') + $TrackedPayloadRoots)
        Invoke-Native -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'commit', '--amend', '--no-edit', '--no-gpg-sign')
        if (-not (Test-TrackedPayload -RepositoryDirectory $RepoDirectory -SourceDirectory $PayloadDirectory -TrackedRoots $TrackedPayloadRoots)) {
            throw 'The upgraded bootstrap commit does not match the v0.1.6 payload.'
        }
        Write-Output 'UPGRADED_BOOTSTRAP=v0.1.5->v0.1.6'
        $PendingInitialPush = $true
    } elseif ($IsRecognizedBootstrap -and -not $TrackedRemoteMain) {
        $PendingInitialPush = $true
    } else {
        $RemoteMain = Invoke-NetworkNativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'ls-remote', '--heads', 'origin', 'main')
        if ($RemoteMain) {
            Invoke-Native -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'switch', 'main')
            Invoke-NetworkNative -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'pull', '--ff-only', 'origin', 'main')
        } elseif ($IsRecognizedBootstrap) {
            $PendingInitialPush = $true
        } else {
            throw 'Remote main is empty but the local repository is not a recognized NLabSim bootstrap. Review it manually.'
        }
    }
} else {
    Copy-TrackedPayload -RepositoryDirectory $RepoDirectory -SourceDirectory $PayloadDirectory -TrackedRoots $TrackedPayloadRoots
    Invoke-Native -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'symbolic-ref', 'HEAD', 'refs/heads/main')
    Invoke-Native -Program 'git.exe' -Arguments (@('-C', $RepoDirectory, 'add', '--') + $TrackedPayloadRoots)
    Invoke-Native -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'config', 'user.name', 'Etymodes')
    Invoke-Native -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'config', 'user.email', 'Etymodes@users.noreply.github.com')
    Invoke-Native -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'commit', '--no-gpg-sign', '-m', $InitialCommitSubject)
    $PendingInitialPush = $true
}

$PostCommitDirty = Invoke-NativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'status', '--porcelain')
if ($PostCommitDirty) {
    throw 'The working tree is not clean after bootstrap commit; setup stopped before build and push.'
}

$VenvDirectory = Join-Path $RepoDirectory '.venv'
$VenvPython = Join-Path $VenvDirectory 'Scripts\python.exe'
$VenvPythonw = Join-Path $VenvDirectory 'Scripts\pythonw.exe'
if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
    Invoke-Native -Program $PythonLauncher -Arguments @($PythonPrefix + @('-m', 'venv', $VenvDirectory))
}
if (-not (Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
    throw "The virtual environment Python was not created: $VenvPython"
}
Write-Output 'VENV=PASS'
Invoke-NetworkNative -Program $VenvPython -Arguments @('-m', 'pip', 'install', '--disable-pip-version-check', '-e', $RepoDirectory)
Write-Output 'DEPENDENCIES=PASS'
Invoke-Native -Program $VenvPython -Arguments @('-m', 'unittest', 'discover', '-s', (Join-Path $RepoDirectory 'tests'), '-v')
Write-Output 'TESTS=PASS'
Invoke-Native -Program $VenvPython -Arguments @('-m', 'compileall', '-q', (Join-Path $RepoDirectory 'nlabsim'), (Join-Path $RepoDirectory 'tests'), (Join-Path $RepoDirectory 'scripts'))
Write-Output 'COMPILE=PASS'

$QtSmokeScript = Join-Path $RepoDirectory 'scripts\qt_smoke.py'
Invoke-Native -Program $VenvPython -Arguments @($QtSmokeScript)

if (-not (Test-Path -LiteralPath $VenvPythonw -PathType Leaf)) {
    throw "The virtual environment GUI launcher was not created: $VenvPythonw"
}
$DesktopDirectory = [Environment]::GetFolderPath('Desktop')
$ShortcutPath = Join-Path $DesktopDirectory 'NLabSim.lnk'
$IconPath = Join-Path $RepoDirectory 'nlabsim\assets\nlabsim.ico'
if (-not (Test-Path -LiteralPath $IconPath -PathType Leaf)) {
    throw "The NLabSim icon was not found: $IconPath"
}
$Shell = New-Object -ComObject WScript.Shell
$Shortcut = $Shell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath = $VenvPythonw
$Shortcut.Arguments = '-m nlabsim'
$Shortcut.WorkingDirectory = $RepoDirectory
$Shortcut.Description = 'NLabSim - NeuroLab Simulation'
$Shortcut.IconLocation = "$IconPath,0"
$Shortcut.Save()
if (-not (Test-Path -LiteralPath $ShortcutPath -PathType Leaf)) {
    throw "The desktop shortcut was not created: $ShortcutPath"
}
$SavedShortcut = $Shell.CreateShortcut($ShortcutPath)
if (
    $SavedShortcut.TargetPath -ne $VenvPythonw -or
    $SavedShortcut.Arguments -ne '-m nlabsim' -or
    $SavedShortcut.WorkingDirectory -ne $RepoDirectory -or
    $SavedShortcut.IconLocation -ne "$IconPath,0"
) {
    throw 'The desktop shortcut target did not pass verification.'
}
Write-Output 'SHORTCUT=PASS'

Write-Output 'NLABSIM_LOCAL_SETUP=PASS'

if ($PendingInitialPush) {
    if (-not $PushInitialCommit) {
        throw 'Use -PushInitialCommit to authorize initialization of public remote main.'
    }
    $RemoteMainBeforePush = Invoke-NetworkNativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'ls-remote', '--heads', 'origin', 'main')
    if ($RemoteMainBeforePush) {
        $RemoteHeadBeforePush = ($RemoteMainBeforePush -split '\s+')[0]
        $LocalHeadBeforePush = Invoke-NativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'rev-parse', 'HEAD')
        if ($RemoteHeadBeforePush -ne $LocalHeadBeforePush) {
            throw 'REMOTE_MAIN_CHANGED: remote main was initialized independently; setup stopped without force-pushing or merging.'
        }
    }
    Invoke-NetworkNative -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'push', '-u', 'origin', 'main')
    $Initialized = $true
}

$Head = Invoke-NativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'rev-parse', 'HEAD')
$FinalDirty = Invoke-NativeText -Program 'git.exe' -Arguments @('-C', $RepoDirectory, 'status', '--porcelain')
if ($FinalDirty) {
    throw 'The final NLabSim working tree is not clean.'
}
Write-Output 'NLABSIM_SETUP=PASS'
Write-Output "INITIALIZED_REMOTE=$Initialized"
Write-Output "REPO=$RepoDirectory"
Write-Output "HEAD=$Head"
Write-Output "SHORTCUT=$ShortcutPath"
Write-Output "SHORTCUT_TARGET=$VenvPythonw"
if ($Launch) {
    try {
        Start-Process -FilePath $ShortcutPath
        Write-Output 'LAUNCH=PASS'
    }
    catch {
        Write-Warning 'NLabSim setup succeeded, but automatic launch failed; use the desktop shortcut.'
        Write-Output 'LAUNCH=FAILED_NONFATAL'
    }
}
