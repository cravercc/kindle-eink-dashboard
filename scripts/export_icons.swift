// Render the Lucide weather icons the dashboard uses as white-on-transparent PNGs
// (assets/icons/, committed). Lucide is ISC-licensed: https://lucide.dev
//
//   npm pack lucide-static && tar -xzf lucide-static-*.tgz      # SVG sources -> package/icons
//   swift scripts/export_icons.swift package/icons assets/icons
import AppKit

let args = CommandLine.arguments
let src = args.count > 1 ? args[1] : "package/icons"
let out = args.count > 2 ? args[2] : "assets/icons"
try? FileManager.default.createDirectory(atPath: out, withIntermediateDirectories: true)

let names = [
    "sun", "moon-star", "cloud-sun", "cloud-moon", "cloud", "cloud-fog", "cloud-drizzle",
    "cloud-rain", "cloud-rain-wind", "cloud-sun-rain", "cloud-snow", "cloud-lightning",
    "alert-triangle", "wind",
]
let px = 480                          // big master; Python scales down
let stroke = "2.25"                   // a touch heavier than Lucide's 2, to hold up on e-ink

for name in names {
    let path = "\(src)/\(name).svg"
    guard var svg = try? String(contentsOfFile: path, encoding: .utf8) else { print("missing \(path)"); continue }
    svg = svg.replacingOccurrences(of: "currentColor", with: "#ffffff")
             .replacingOccurrences(of: "stroke-width=\"2\"", with: "stroke-width=\"\(stroke)\"")
    guard let img = NSImage(data: svg.data(using: .utf8)!) else { print("can't read \(name)"); continue }
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px,
                               bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                               colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    img.draw(in: NSRect(x: 0, y: 0, width: px, height: px))
    NSGraphicsContext.restoreGraphicsState()
    try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: "\(out)/\(name).png"))
    print("wrote \(name)")
}
