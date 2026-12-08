// Export the SF Symbols the dashboard uses as white-on-transparent PNGs.
//   swift scripts/export_symbols.swift assets/symbols
// Personal use only: Apple's SF Symbols license covers Apple-platform apps.
import AppKit

let out = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "assets/symbols"
try? FileManager.default.createDirectory(atPath: out, withIntermediateDirectories: true)

let names = [
    "sun.max", "moon.stars", "moon.fill", "cloud.sun", "cloud.moon", "cloud", "cloud.fog",
    "cloud.drizzle", "cloud.rain", "cloud.heavyrain", "cloud.sun.rain", "cloud.snow",
    "cloud.bolt.rain", "exclamationmark.triangle", "wind",
]
let pointSize: CGFloat = 400   // big master; Python scales down

for name in names {
    guard let base = NSImage(systemSymbolName: name, accessibilityDescription: nil) else {
        print("missing \(name)"); continue
    }
    let cfg = NSImage.SymbolConfiguration(pointSize: pointSize, weight: .semibold)
        .applying(NSImage.SymbolConfiguration(paletteColors: [.white]))
    let img = base.withSymbolConfiguration(cfg)!
    let size = img.size
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(size.width), pixelsHigh: Int(size.height),
                               bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
                               colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    img.draw(in: NSRect(origin: .zero, size: size))
    NSGraphicsContext.restoreGraphicsState()
    try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: "\(out)/\(name).png"))
    print("wrote \(name) \(Int(size.width))x\(Int(size.height))")
}
