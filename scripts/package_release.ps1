<#
    打包发布产物：桌面 zip + 手机 APK，产物名固定，供上传脚本使用。

    用法（在仓库根目录）：
        powershell -ExecutionPolicy Bypass -File scripts/package_release.ps1

    产物：
        dist/afu-controller-windows-x64.zip
        dist/afu-controller-android.apk
#>
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

$py = Join-Path $root "server\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "找不到 server/.venv，请先按 README 建好虚拟环境" }

Write-Host "== 1/4 版本号校验 =="
& $py "scripts/release_check.py"
if ($LASTEXITCODE -ne 0) { throw "版本号不一致，已中止" }

Write-Host "== 2/4 打包桌面端 =="
Push-Location desktop
try {
    & $py -m PyInstaller --noconfirm "阿福代肝控制器.spec"
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 失败" }
} finally {
    Pop-Location
}

Write-Host "== 3/4 压缩桌面端 =="
$dist = Join-Path $root "dist"
New-Item -ItemType Directory -Force -Path $dist | Out-Null
$zip = Join-Path $dist "afu-controller-windows-x64.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
$appDir = Join-Path $dist "阿福代肝控制器"
if (-not (Test-Path $appDir)) { throw "找不到打包目录 $appDir" }
Compress-Archive -Path $appDir -DestinationPath $zip -Force

Write-Host "== 4/4 构建手机 APK =="
Push-Location android
try {
    .\gradlew.bat assembleRelease
    if ($LASTEXITCODE -ne 0) { throw "Gradle 构建失败" }
} finally {
    Pop-Location
}
$apk = Join-Path $root "android\app\build\outputs\apk\release\app-release.apk"
if (-not (Test-Path $apk)) { throw "找不到 APK：$apk" }
Copy-Item $apk (Join-Path $dist "afu-controller-android.apk") -Force

Write-Host ""
Write-Host "完成："
Get-ChildItem $dist -Filter "afu-controller-*" | ForEach-Object { Write-Host ("  " + $_.Name + "  " + $_.Length) }
