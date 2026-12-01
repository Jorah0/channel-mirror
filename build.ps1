# Builds dist\ChannelMirror.exe (single file, no console). Run from this folder:  .\build.ps1
# Signed with the newest valid code-signing certificate of this Windows user called CN=$publisher, when there is one.
# The Android app (dist\ChannelMirror-Remote.apk, from .\build-apk.ps1) goes inside when it's built, so the exe offers it.
python -m pip install --quiet pyinstaller numpy
$apk = @()
if ((Test-Path dist\ChannelMirror-Remote.apk) -and (Test-Path dist\ChannelMirror-Remote.apk.json)) {
    $apk = "--add-data", "dist\ChannelMirror-Remote.apk;.", "--add-data", "dist\ChannelMirror-Remote.apk.json;."
    Write-Host "Bundling the Android app: $((Get-Content dist\ChannelMirror-Remote.apk.json -Raw).Trim())"
} else { Write-Host "No Android app in dist\ (.\build-apk.ps1): the exe won't offer one" }

# what Windows shows for the exe (Properties > Details, Task Manager, the firewall's question)
$publisher = "Jorah0"
$v = python -c "from cmlib.install import VERSION; print(VERSION)"
if ($LASTEXITCODE -or $v -notmatch '^\d+(\.\d+){1,3}$') { Write-Host "Couldn't read VERSION (cmlib\install.py)"; exit 1 }
$four = (($v -split '\.') + 0, 0, 0)[0..3] -join ', '
New-Item -ItemType Directory -Force build | Out-Null
@"
VSVersionInfo(ffi=FixedFileInfo(filevers=($four), prodvers=($four)), kids=[
    StringFileInfo([StringTable('040904B0', [
        StringStruct('CompanyName', '$publisher'), StringStruct('FileDescription', 'Mirradeck'),
        StringStruct('FileVersion', '$v'), StringStruct('InternalName', 'ChannelMirror'),
        StringStruct('OriginalFilename', 'ChannelMirror.exe'), StringStruct('ProductName', 'Mirradeck'),
        StringStruct('ProductVersion', '$v')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
"@ | Set-Content build\version_info.txt -Encoding ASCII
python -m PyInstaller --noconfirm --clean --onefile --windowed --name ChannelMirror `
    --version-file build\version_info.txt --icon icon.ico --add-data "icon.ico;." --add-data "icon.png;." @apk --exclude-module cv2 channel_mirror.py  # cv2: only the selftest's optional QR read-back
if ($LASTEXITCODE) { exit $LASTEXITCODE }

# ponytail: no time stamp, so a signature ends with its certificate; add -TimestampServer once it's one Windows trusts
$cert = Get-ChildItem Cert:\CurrentUser\My -CodeSigningCert | Sort-Object NotAfter | Where-Object {
    $_.HasPrivateKey -and $_.NotAfter -gt (Get-Date) -and $_.Subject -match "^CN=$publisher(,|$)" } | Select-Object -Last 1
if ($cert) {
    $exe = "$PWD\dist\ChannelMirror.exe"
    Set-AuthenticodeSignature $exe -Certificate $cert -HashAlgorithm SHA256 | Out-Null
    $sig = Get-AuthenticodeSignature $exe  # UnknownError: signed and whole, by a certificate this PC doesn't trust (self-signed)
    if ($sig.SignerCertificate.Thumbprint -ne $cert.Thumbprint -or "$($sig.Status)" -notin "Valid", "UnknownError") {
        Write-Host "Signing failed: $($sig.Status) $($sig.StatusMessage)"; exit 1
    }
    Write-Host "Signed: $($cert.Subject), until $($cert.NotAfter.ToString('yyyy-MM-dd'))"
} else { Write-Host "Not signed: no code-signing certificate CN=$publisher here" }
Write-Host "Built: $PWD\dist\ChannelMirror.exe"
exit 0
