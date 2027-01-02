import SwiftUI

// The narrow hub's navigation, page and panel colors in ki/web/style.css and theme.css.
enum KI {
    static let forest = Color(rgb: 0x122920)
    static let current = Color(rgb: 0x26483A)
    static let mint = Color(rgb: 0xB0EFBE)
    static let quiet = Color(rgb: 0xC0D5C9)
    static let page = Color(rgb: 0xF6F6F1, dark: 0x151A17)
    static let panel = Color(rgb: 0xFFFFFF, dark: 0x202B26)
    static let edge = Color(rgb: 0xD6DFD9, dark: 0x3E5148)
    static let soft = Color(rgb: 0xE7F2EB, dark: 0x243F33)
    static let ink = Color(rgb: 0x252923, dark: 0xE4EBE5)
    static let dim = Color(rgb: 0x53665B, dark: 0xADBFB5)
    static let leaf = Color(rgb: 0x176449, dark: 0xABEDC5)
}

private extension Color {
    init(rgb: Int, dark: Int? = nil) {
        self.init(uiColor: UIColor { style in
            let value = style.userInterfaceStyle == .dark ? dark ?? rgb : rgb
            return UIColor(red: CGFloat(value >> 16) / 255,
                           green: CGFloat((value >> 8) & 255) / 255,
                           blue: CGFloat(value & 255) / 255, alpha: 1)
        })
    }
}

extension View {
    func panel(_ color: Color = KI.panel) -> some View {
        background(color, in: RoundedRectangle(cornerRadius: 14))
            .overlay { RoundedRectangle(cornerRadius: 14).strokeBorder(KI.edge) }
    }

    func sectionLabel() -> some View {
        font(.system(.caption, design: .monospaced, weight: .semibold))
            .tracking(1.2).textCase(.uppercase).foregroundStyle(KI.leaf)
            .accessibilityAddTraits(.isHeader)
    }

    func pageTitle() -> some View {
        font(.largeTitle.bold()).tracking(-1).foregroundStyle(KI.ink).dynamicTypeSize(...DynamicTypeSize.accessibility3)
            .accessibilityAddTraits(.isHeader)
    }

    func storylightBar() -> some View {
        navigationBarTitleDisplayMode(.inline)
            .toolbarBackground(KI.forest, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
            .toolbarColorScheme(.dark, for: .navigationBar)
    }
}

struct PrimaryButton: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.font(.headline)
            .padding(.horizontal, 14).frame(minHeight: 44)
            .foregroundStyle(KI.page)
            .background(KI.leaf, in: RoundedRectangle(cornerRadius: 10))
            .opacity(configuration.isPressed ? 0.7 : 1)
    }
}

struct NavigationChoice: View {
    @Environment(\.dynamicTypeSize) private var size
    let title: String
    let symbol: String
    let selected: Bool
    var count: Int = 0
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack(spacing: 8) {
                if size < .xxLarge || count == 0 { Image(systemName: symbol) }
                Text(title)
                if count > 0 {
                    Text(count > 99 ? "99+" : "\(count)").font(.caption.bold()).accessibilityLabel("\(count)").padding(.horizontal, 7)
                        .background(KI.mint, in: Capsule()).foregroundStyle(KI.forest)
                }
            }
            .font(.subheadline.weight(.semibold))
            .frame(maxWidth: .infinity, minHeight: 44)
            .foregroundStyle(selected ? .white : KI.quiet)
            .background(selected ? KI.current : .clear)
            .overlay(alignment: .leading) {
                if selected { Rectangle().fill(KI.mint).frame(width: 4) }
            }
            .clipShape(RoundedRectangle(cornerRadius: 9))
            .contentShape(Rectangle())
        }
        .accessibilityAddTraits(selected ? .isSelected : [])
        .buttonStyle(.plain)
    }
}

struct NavigationStrip<Content: View>: View {
    @ViewBuilder let content: () -> Content

    var body: some View {
        HStack(spacing: 6) { content() }
            .dynamicTypeSize(...DynamicTypeSize.xxxLarge)
            .padding(.horizontal, 16).padding(.bottom, 10)
            .background(KI.forest)
    }
}

struct Spotlight<Content: View>: View {
    @ViewBuilder let content: () -> Content

    var body: some View {
        content().foregroundStyle(.white)
            .padding(20).frame(maxWidth: .infinity, alignment: .leading)
            .background {
                Canvas { context, size in
                    var dots = Path()
                    for y in stride(from: 6, to: size.height, by: 12) {
                        for x in stride(from: 6, to: size.width, by: 12) {
                            dots.addEllipse(in: CGRect(x: x, y: y, width: 2, height: 2))
                        }
                    }
                    context.fill(dots, with: .color(KI.mint.opacity(0.13)))
                }
                .background(LinearGradient(colors: [KI.forest, KI.current],
                                           startPoint: .leading, endPoint: .topTrailing))
            }
            .clipShape(RoundedRectangle(cornerRadius: 16))
    }
}

struct Page<Content: View>: View {
    @ViewBuilder let content: () -> Content

    var body: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 18) { content() }
                .padding(.horizontal, 18).padding(.vertical, 20)
        }
        .scrollDismissesKeyboard(.interactively)
        .background(KI.page)
    }
}
