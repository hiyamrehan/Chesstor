# Build the app logo and Android icons from design/chesstor-logo-source.png (2000x2000, bronze knight on dark).
# Uses only the .NET imaging that ships with Windows. Run from app/:  powershell -File scripts/make-icons.ps1
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @"
using System; using System.Drawing; using System.Drawing.Imaging; using System.Runtime.InteropServices;
public static class Knight {
  // Keep the bronze knight, make the dark background transparent (alpha from brightness), crop to the knight.
  public static Bitmap Cutout(Bitmap src, int lo, int hi, int pad) {
    int w = src.Width, h = src.Height;
    var s = src.Clone(new Rectangle(0, 0, w, h), PixelFormat.Format32bppArgb);
    var d = s.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.ReadWrite, PixelFormat.Format32bppArgb);
    var px = new byte[d.Stride * h]; Marshal.Copy(d.Scan0, px, 0, px.Length);
    int x0 = w, y0 = h, x1 = 0, y1 = 0;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
      int i = y * d.Stride + x * 4;
      int lum = (px[i] * 114 + px[i + 1] * 587 + px[i + 2] * 299) / 1000;
      int a = Math.Max(0, Math.Min(255, (lum - lo) * 255 / (hi - lo)));
      px[i] = 0x6F; px[i + 1] = 0x8D; px[i + 2] = 0xB0; px[i + 3] = (byte)a;   // #B08D6F
      if (a > 8) { x0 = Math.Min(x0, x); y0 = Math.Min(y0, y); x1 = Math.Max(x1, x); y1 = Math.Max(y1, y); }
    }
    Marshal.Copy(px, 0, d.Scan0, px.Length); s.UnlockBits(d);
    var r = Rectangle.FromLTRB(Math.Max(0, x0 - pad), Math.Max(0, y0 - pad), Math.Min(w, x1 + pad + 1), Math.Min(h, y1 + pad + 1));
    return s.Clone(r, PixelFormat.Format32bppArgb);
  }
}
"@

function New-Canvas([int]$w, [int]$h, $bg) {
    $b = New-Object System.Drawing.Bitmap $w, $h, ([System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [System.Drawing.Graphics]::FromImage($b)
    $g.InterpolationMode = "HighQualityBicubic"; $g.SmoothingMode = "AntiAlias"; $g.PixelOffsetMode = "HighQuality"
    if ($bg) { $g.Clear($bg) } else { $g.Clear([System.Drawing.Color]::Transparent) }
    return @($b, $g)
}
# Draw $img centred, scaled so its height is $frac of the canvas height.
function Add-Centred($g, $img, [int]$w, [int]$h, [double]$frac) {
    $sh = [int]($h * $frac); $sw = [int]($img.Width * $sh / $img.Height)
    $g.DrawImage($img, [int](($w - $sw) / 2), [int](($h - $sh) / 2), $sw, $sh)
}
function Save-Png($b, $path) { $b.Save((Resolve-Path -LiteralPath (Split-Path $path)).Path + "\" + (Split-Path $path -Leaf), [System.Drawing.Imaging.ImageFormat]::Png) }

$src = [System.Drawing.Bitmap]::FromFile((Resolve-Path "design/chesstor-logo-source.png").Path)
$knight = [Knight]::Cutout($src, 60, 150, 6)
$dark = [System.Drawing.ColorTranslator]::FromHtml("#1B1B1B")
$res = "android/app/src/main/res"

# In-app logo (splash): transparent knight, 360 px tall.
$c = New-Canvas ([int]($knight.Width * 360 / $knight.Height)) 360 $null
$c[1].DrawImage($knight, 0, 0, $c[0].Width, 360); Save-Png $c[0] "src/imports/chesstor-logo.png"

# Browser tab icon.
$c = New-Canvas 192 192 $dark; Add-Centred $c[1] $knight 192 192 0.74; Save-Png $c[0] "public/favicon.png"

$sizes = @{ mdpi = 48; hdpi = 72; xhdpi = 96; xxhdpi = 144; xxxhdpi = 192 }
foreach ($k in $sizes.Keys) {
    $n = $sizes[$k]
    # Legacy square icon: the source image as designed.
    $c = New-Canvas $n $n $dark; Add-Centred $c[1] $knight $n $n 0.70; Save-Png $c[0] "$res/mipmap-$k/ic_launcher.png"
    # Round icon: same, clipped to a circle.
    $c = New-Canvas $n $n $null
    $brush = New-Object System.Drawing.SolidBrush $dark; $c[1].FillEllipse($brush, 0, 0, $n - 1, $n - 1)
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath; $path.AddEllipse(0, 0, $n - 1, $n - 1); $c[1].SetClip($path)
    Add-Centred $c[1] $knight $n $n 0.62; Save-Png $c[0] "$res/mipmap-$k/ic_launcher_round.png"
    # Adaptive foreground (108dp canvas, keep the knight inside the 66dp safe zone).
    $f = [int]($n * 108 / 48)
    $c = New-Canvas $f $f $null; Add-Centred $c[1] $knight $f $f 0.50; Save-Png $c[0] "$res/mipmap-$k/ic_launcher_foreground.png"
}

# Native launch screen (shown before the web view loads): dark with the knight.
Get-ChildItem $res -Recurse -Filter splash.png | ForEach-Object {
    $o = [System.Drawing.Image]::FromFile($_.FullName); $w = $o.Width; $h = $o.Height; $o.Dispose()
    $c = New-Canvas $w $h $dark; Add-Centred $c[1] $knight $w $h ([Math]::Min(0.22, 0.22 * $w / $h * 1.6))
    Save-Png $c[0] $_.FullName
}
"done"
