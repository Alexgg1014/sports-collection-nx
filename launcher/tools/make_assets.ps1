# Makes the launcher's assets.bin and icons.
#
#   make_assets.ps1 -Out <folder>                        the project's own drawings (what the repository ships)
#   make_assets.ps1 -Out <folder> -Cover <your picture>  cards and icons cut from a picture of yours, for your own console
#
# A cover is cut by fractions of its size; the defaults fit a front cover with one game on the upper half and the
# other on the lower half, and a spine on the left. Writes assets.bin, icon.jpg, icon-sports.jpg, icon-resort.jpg.
param(
  [Parameter(Mandatory = $true)][string]$Out,
  [string]$Cover = '',
  [string]$Fonts = '',
  [double]$Left = 0.100, [double]$Right = 0.984, [double]$Top1 = 0.004, [double]$Top2 = 0.417, [double]$IconTop = 0.095
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing, PresentationCore, WindowsBase
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.IO;
using System.Runtime.InteropServices;
public static class LauncherAssets {
  static int[] Pixels(Bitmap b) {
    var d = b.LockBits(new Rectangle(0, 0, b.Width, b.Height), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
    var p = new int[b.Width * b.Height];
    Marshal.Copy(d.Scan0, p, 0, p.Length);
    b.UnlockBits(d);
    return p;
  }
  public static void WriteImage(BinaryWriter w, Bitmap b) {
    w.Write(b.Width); w.Write(b.Height);
    foreach (int v in Pixels(b)) { w.Write((byte)(v >> 16)); w.Write((byte)(v >> 8)); w.Write((byte)v); w.Write((byte)255); }
  }
  public static void WriteFont(BinaryWriter w, FontFamily family, float size) {
    using (var font = new Font(family, size, GraphicsUnit.Pixel))
    using (var probe = new Bitmap(8, 8))
    using (var pg = Graphics.FromImage(probe)) {
      var f = new StringFormat(StringFormat.GenericTypographic);
      f.FormatFlags |= StringFormatFlags.MeasureTrailingSpaces;
      pg.TextRenderingHint = TextRenderingHint.AntiAlias;
      int h = ((int)Math.Ceiling(font.GetHeight(pg)) + 3) & ~1;
      var glyphs = new MemoryStream(); var alpha = new MemoryStream(); var gw = new BinaryWriter(glyphs);
      for (int c = 32; c < 127; c++) {
        string s = ((char)c).ToString();
        int advance = (int)Math.Round(pg.MeasureString(s, font, PointF.Empty, f).Width), cell = advance + 8;
        gw.Write((short)cell); gw.Write((short)advance);
        using (var b = new Bitmap(cell, h, PixelFormat.Format32bppArgb)) {
          using (var g = Graphics.FromImage(b)) {
            g.Clear(Color.Black);
            g.TextRenderingHint = TextRenderingHint.AntiAlias;
            g.DrawString(s, font, Brushes.White, new PointF(4, 0), f);
          }
          foreach (int v in Pixels(b)) alpha.WriteByte((byte)v);
        }
      }
      while (alpha.Length % 4 != 0) alpha.WriteByte(0);
      w.Write(h); w.Write((int)alpha.Length); w.Write(glyphs.ToArray()); w.Write(alpha.ToArray());
    }
  }
  public static Bitmap Canvas(int w, int h, Action<Graphics> draw) {
    var b = new Bitmap(w, h, PixelFormat.Format32bppArgb);
    using (var g = Graphics.FromImage(b)) {
      g.SmoothingMode = SmoothingMode.AntiAlias;
      g.InterpolationMode = InterpolationMode.HighQualityBicubic;
      g.PixelOffsetMode = PixelOffsetMode.HighQuality;
      draw(g);
    }
    return b;
  }
  public static Bitmap Cut(Bitmap src, double x, double y, double cw, double ch, int w, int h) {
    return Canvas(w, h, g => {
      g.Clear(Color.White);
      using (var a = new ImageAttributes()) {
        a.SetWrapMode(WrapMode.TileFlipXY);  // no grey edge from the filter
        g.DrawImage(src, new Rectangle(0, 0, w, h), (float)x, (float)y, (float)cw, (float)ch, GraphicsUnit.Pixel, a);
      }
    });
  }
  static Brush Down(Color a, Color b, int h) { return new LinearGradientBrush(new Rectangle(0, -1, 10, h + 2), a, b, 90f); }
  static void Ball(Graphics g, float x, float y, float r, Color light, Color dark) {
    using (var p = new GraphicsPath()) {
      p.AddEllipse(x - r, y - r, r * 2, r * 2);
      using (var b = new PathGradientBrush(p)) {
        b.CenterPoint = new PointF(x - r * 0.35f, y - r * 0.4f);
        b.CenterColor = light; b.SurroundColors = new[] { dark };
        g.FillPath(b, p);
      }
    }
  }
  static void Seam(Graphics g, float x, float y, float r) {
    using (var p = new Pen(Color.White, r * 0.09f)) {
      g.DrawArc(p, x - r * 1.75f, y - r * 0.9f, r * 1.8f, r * 1.8f, -58, 116);
      g.DrawArc(p, x - r * 0.05f, y - r * 0.9f, r * 1.8f, r * 1.8f, 122, 116);
    }
  }
  public static Bitmap Background() {
    return Canvas(1280, 720, g => {
      using (var b = Down(Color.FromArgb(250, 253, 255), Color.FromArgb(206, 230, 244), 720)) g.FillRectangle(b, 0, 0, 1280, 720);
      using (var b = new SolidBrush(Color.FromArgb(70, 255, 255, 255)))
        for (int i = 0; i < 4; i++) g.FillEllipse(b, -300 + i * 420, 470 - i % 2 * 50, 720, 620);
    });
  }
  // Court: our own drawing, a ball crossing a net at dusk.
  public static void Court(Graphics g, int w, int h) {
    using (var b = Down(Color.FromArgb(255, 196, 120), Color.FromArgb(250, 128, 114), h)) g.FillRectangle(b, 0, 0, w, h);
    using (var b = new SolidBrush(Color.FromArgb(38, 120, 130))) g.FillRectangle(b, 0, h * 0.62f, w, h);
    using (var p = new Pen(Color.FromArgb(235, 250, 250), h * 0.014f)) {
      g.DrawLine(p, w * 0.06f, h * 1.02f, w * 0.30f, h * 0.62f);
      g.DrawLine(p, w * 0.94f, h * 1.02f, w * 0.70f, h * 0.62f);
      g.DrawLine(p, w * 0.17f, h * 0.84f, w * 0.83f, h * 0.84f);
    }
    using (var p = new Pen(Color.FromArgb(120, 255, 255, 255), h * 0.006f)) {
      for (int i = 0; i <= 26; i++) g.DrawLine(p, w * i / 26f, h * 0.47f, w * i / 26f, h * 0.66f);
      for (int i = 0; i <= 5; i++) g.DrawLine(p, 0, h * (0.47f + i * 0.038f), w, h * (0.47f + i * 0.038f));
    }
    using (var b = new SolidBrush(Color.White)) g.FillRectangle(b, 0, h * 0.45f, w, h * 0.026f);
    for (int i = 0; i < 6; i++)
      using (var b = new SolidBrush(Color.FromArgb(20 + i * 16, 255, 255, 255))) {
        float r = h * (0.03f + i * 0.012f);
        g.FillEllipse(b, w * (0.20f + i * 0.062f) - r, h * (0.40f - i * 0.028f) - r, r * 2, r * 2);
      }
    Ball(g, w * 0.62f, h * 0.27f, h * 0.15f, Color.FromArgb(240, 255, 130), Color.FromArgb(150, 190, 30));
    Seam(g, w * 0.62f, h * 0.27f, h * 0.15f);
  }
  // Lagoon: our own drawing, a sailing boat and a palm under a big sun.
  public static void Lagoon(Graphics g, int w, int h) {
    using (var b = Down(Color.FromArgb(120, 210, 250), Color.FromArgb(225, 248, 250), h)) g.FillRectangle(b, 0, 0, w, h);
    Ball(g, w * 0.74f, h * 0.28f, h * 0.16f, Color.FromArgb(255, 250, 200), Color.FromArgb(255, 200, 70));
    Color[] sea = { Color.FromArgb(60, 190, 200), Color.FromArgb(34, 160, 186), Color.FromArgb(22, 126, 164) };
    for (int k = 0; k < 3; k++) {
      if (k == 1) {
        using (var b = new SolidBrush(Color.FromArgb(170, 80, 50)))
          g.FillPolygon(b, new[] { new PointF(w * .50f, h * .66f), new PointF(w * .72f, h * .66f), new PointF(w * .68f, h * .76f), new PointF(w * .54f, h * .76f) });
        using (var b = new SolidBrush(Color.White))
          g.FillPolygon(b, new[] { new PointF(w * .605f, h * .28f), new PointF(w * .605f, h * .64f), new PointF(w * .50f, h * .64f) });
        using (var b = new SolidBrush(Color.FromArgb(255, 120, 90)))
          g.FillPolygon(b, new[] { new PointF(w * .62f, h * .34f), new PointF(w * .62f, h * .64f), new PointF(w * .71f, h * .64f) });
      }
      var pts = new PointF[43];
      for (int i = 0; i <= 40; i++)
        pts[i] = new PointF(w * i / 40f, h * (0.62f + k * 0.11f) + (float)Math.Sin(i * 0.55 + k * 1.9) * h * 0.018f);
      pts[41] = new PointF(w, h); pts[42] = new PointF(0, h);
      using (var b = new SolidBrush(sea[k])) g.FillPolygon(b, pts);
    }
    using (var b = new SolidBrush(Color.FromArgb(244, 222, 160))) g.FillEllipse(b, -w * 0.12f, h * 0.80f, w * 0.60f, h * 0.5f);
    using (var p = new Pen(Color.FromArgb(150, 100, 60), h * 0.035f)) g.DrawBezier(p, w * .16f, h * .86f, w * .17f, h * .66f, w * .20f, h * .48f, w * .25f, h * .36f);
    float px = w * 0.25f, py = h * 0.36f;
    for (int i = 0; i < 6; i++) {
      double a = Math.PI * (1.06 + i * 0.176);
      float ex = px + (float)Math.Cos(a) * h * 0.27f, ey = py + (float)Math.Sin(a) * h * 0.13f + h * 0.10f;
      using (var path = new GraphicsPath())
      using (var b = new SolidBrush(i % 2 == 0 ? Color.FromArgb(44, 150, 84) : Color.FromArgb(70, 178, 96))) {
        path.AddBezier(px, py, (px + ex) / 2, py - h * 0.17f, ex, ey - h * 0.12f, ex, ey);
        path.AddBezier(ex, ey, (px + ex) / 2, ey - h * 0.13f, px, py - h * 0.02f, px, py);
        g.FillPath(b, path);
      }
    }
  }
  public static void SaveJpeg(Bitmap b, string path) {
    foreach (var c in ImageCodecInfo.GetImageEncoders())
      if (c.MimeType == "image/jpeg") {
        var p = new EncoderParameters(1);
        p.Param[0] = new EncoderParameter(System.Drawing.Imaging.Encoder.Quality, 90L);
        using (var flat = new Bitmap(b.Width, b.Height, PixelFormat.Format24bppRgb)) {
          using (var g = Graphics.FromImage(flat)) { g.Clear(Color.White); g.DrawImage(b, 0, 0, b.Width, b.Height); }
          flat.Save(path, c, p);
        }
      }
  }
}
'@

if (-not $Fonts) { $Fonts = Join-Path (Split-Path $PSScriptRoot) 'fonts' }
New-Item -ItemType Directory -Force $Out | Out-Null
$collection = New-Object Drawing.Text.PrivateFontCollection
foreach ($f in 'Nunito-Bold.ttf', 'Nunito-SemiBold.ttf') { $collection.AddFontFile((Join-Path $Fonts $f)) }
$bold = $collection.Families | Where-Object { $_.Name -eq 'Nunito' } | Select-Object -First 1
$semi = $collection.Families | Where-Object { $_.Name -like '*SemiBold*' } | Select-Object -First 1
if (-not $bold) { $bold = $collection.Families[0] }
if (-not $semi) { $semi = $bold }

$W = 500; $H = 281
if ($Cover) {
  # Through WPF, so any format Windows can read works (.webp too).
  $stream = [IO.File]::OpenRead((Resolve-Path -LiteralPath $Cover).Path)
  try {
    $frame = [Windows.Media.Imaging.BitmapDecoder]::Create($stream, 'PreservePixelFormat', 'OnLoad').Frames[0]
    $png = New-Object Windows.Media.Imaging.PngBitmapEncoder
    $png.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($frame))
    $ms = New-Object IO.MemoryStream
    $png.Save($ms)
  } finally { $stream.Dispose() }
  $src = New-Object Drawing.Bitmap $ms
  $x = $src.Width * $Left; $cw = $src.Width * ($Right - $Left); $ch = $cw * $H / $W
  $card1 = [LauncherAssets]::Cut($src, $x, $src.Height * $Top1, $cw, $ch, $W, $H)
  $card2 = [LauncherAssets]::Cut($src, $x, $src.Height * $Top2, $cw, $ch, $W, $H)
  $icon = [LauncherAssets]::Cut($src, $x, $src.Height * $IconTop, $cw, $cw, 256, 256)
  $fit = { param($card) [LauncherAssets]::Canvas(256, 256, [Action[Drawing.Graphics]] { param($g) $g.Clear([Drawing.Color]::White); $g.DrawImage($card, 0, 56, 256, 144) }.GetNewClosure()) }
  $icon1 = & $fit $card1; $icon2 = & $fit $card2
} else {
  $court = [Action[Drawing.Graphics]] { param($g) [LauncherAssets]::Court($g, $W, $H) }
  $lagoon = [Action[Drawing.Graphics]] { param($g) [LauncherAssets]::Lagoon($g, $W, $H) }
  $card1 = [LauncherAssets]::Canvas($W, $H, $court)
  $card2 = [LauncherAssets]::Canvas($W, $H, $lagoon)
  $icon1 = [LauncherAssets]::Canvas(256, 256, [Action[Drawing.Graphics]] { param($g) [LauncherAssets]::Court($g, 256, 256) })
  $icon2 = [LauncherAssets]::Canvas(256, 256, [Action[Drawing.Graphics]] { param($g) [LauncherAssets]::Lagoon($g, 256, 256) })
  $icon = [LauncherAssets]::Canvas(256, 256, [Action[Drawing.Graphics]] { param($g)
      $s = $g.Save(); [LauncherAssets]::Court($g, 256, 256); $g.Restore($s)
      $half = New-Object Drawing.Drawing2D.GraphicsPath
      $half.AddPolygon([Drawing.PointF[]]@((New-Object Drawing.PointF 0, 256), (New-Object Drawing.PointF 256, 0), (New-Object Drawing.PointF 256, 256)))
      $g.SetClip($half); [LauncherAssets]::Lagoon($g, 256, 256); $g.ResetClip()
      $pen = New-Object Drawing.Pen ([Drawing.Color]::White), 9
      $g.DrawLine($pen, -4, 260, 260, -4)
    })
}

$path = Join-Path (Resolve-Path -LiteralPath $Out).Path 'assets.bin'
$file = [IO.File]::Create($path)
$w2 = New-Object IO.BinaryWriter $file
try {
  $w2.Write([int]0x414C5357)
  [LauncherAssets]::WriteImage($w2, [LauncherAssets]::Background())
  [LauncherAssets]::WriteImage($w2, $card1)
  [LauncherAssets]::WriteImage($w2, $card2)
  [LauncherAssets]::WriteFont($w2, $bold, 46)
  [LauncherAssets]::WriteFont($w2, $bold, 30)
  [LauncherAssets]::WriteFont($w2, $semi, 21)
} finally { $w2.Dispose() }
$dir = Split-Path $path
[LauncherAssets]::SaveJpeg($icon, "$dir\icon.jpg")
[LauncherAssets]::SaveJpeg($icon1, "$dir\icon-sports.jpg")
[LauncherAssets]::SaveJpeg($icon2, "$dir\icon-resort.jpg")
Get-ChildItem $dir -File | ForEach-Object { '{0,9} {1}' -f $_.Length, $_.Name }
