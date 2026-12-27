$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class StudyWindow {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint p);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
    public struct RECT { public int Left, Top, Right, Bottom; }
}
'@
$handle = [StudyWindow]::GetForegroundWindow()
if ($handle -eq [IntPtr]::Zero) { throw 'No foreground window' }
$pidValue = [uint32]0
[void][StudyWindow]::GetWindowThreadProcessId($handle, [ref]$pidValue)
$process = Get-Process -Id $pidValue
$root = [System.Windows.Automation.AutomationElement]::FromHandle($handle)
$title = $root.Current.Name
$blocked = 'password|credential|bank|payment|wallet|lockapp|logonui|keepass|bitwarden|1password|支付|密码|银行|微信|wechat|weixin|飞书|feishu|study-companion|floating-preview'
if (($process.ProcessName + ' ' + $title) -match $blocked) { [Console]::Write('{"skipped":true}'); exit }
try {
    $focused = [System.Windows.Automation.AutomationElement]::FocusedElement
    if ($null -ne $focused -and $focused.Current.IsPassword) { [Console]::Write('{"skipped":true}'); exit }
} catch { [Console]::Write('{"skipped":true}'); exit }
$domain = ''
if ($process.ProcessName -match '^(chrome|msedge|firefox|brave|opera)$') {
    $found = $false
    $condition = [System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Edit)
    foreach ($entry in $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $condition)) {
        try {
            if ($entry.Current.IsPassword) { continue }
            $value = $entry.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).Current.Value
            if ($value -match '^https?://') {
                $uri = [Uri]$value
                if ($uri.Host -match 'bank|pay|wallet|account|login|signin|passport') { [Console]::Write('{"skipped":true}'); exit }
                $domain = $uri.Host
                $found = $true
                break
            }
        } catch { }
    }
    if (-not $found) { [Console]::Write('{"skipped":true}'); exit }
}
$rect = [StudyWindow+RECT]::new()
if (-not [StudyWindow]::GetWindowRect($handle, [ref]$rect)) { throw 'No window bounds' }
$width = $rect.Right - $rect.Left; $height = $rect.Bottom - $rect.Top
if ($width -le 0 -or $height -le 0 -or $width -gt 7680 -or $height -gt 4320) { throw 'Invalid window bounds' }
$bitmap = [System.Drawing.Bitmap]::new($width, $height)
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$stream = [System.IO.MemoryStream]::new()
try {
    $graphics.CopyFromScreen($rect.Left, $rect.Top, 0, 0, $bitmap.Size)
    if ([StudyWindow]::GetForegroundWindow() -ne $handle) { [Console]::Write('{"skipped":true}'); exit }
    $bitmap.Save($stream, [System.Drawing.Imaging.ImageFormat]::Jpeg)
    if ($stream.Length -gt 8000000) { throw 'Image too large' }
    $json = @{ app = $process.ProcessName; domain = $domain; image = [Convert]::ToBase64String($stream.ToArray()) } | ConvertTo-Json -Compress
    [Console]::Write($json)
} finally { $graphics.Dispose(); $bitmap.Dispose(); $stream.Dispose() }
