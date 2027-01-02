import ImageIO
import SwiftUI

private struct RecipeImage: View {
    let recipe: Recipe
    let hero: Bool
    @EnvironmentObject private var store: SavourStore
    @State private var image: UIImage?

    var body: some View {
        let url = store.imageURL(recipe)
        Rectangle()
            .fill(Color.tomato.opacity(0.09))
            .aspectRatio(hero ? 1.65 : 1, contentMode: .fit)
            .overlay {
                if let image {
                    Image(uiImage: image).resizable().scaledToFill()
                } else {
                    Image(systemName: "fork.knife").font(.title).foregroundStyle(Color.tomato)
                }
            }
            .clipShape(RoundedRectangle(cornerRadius: hero ? 20 : 14))
            .accessibilityHidden(true)
            .task(id: (url?.path ?? "") + (hero ? "-large" : "-small")) {
                image = nil
                guard let url else { return }
                let size = hero ? 1200 : 330
                let loaded = await Task.detached(priority: .utility) { () -> CGImage? in
                    guard let source = CGImageSourceCreateWithURL(url as CFURL, nil) else { return nil }
                    return CGImageSourceCreateThumbnailAtIndex(source, 0, [
                        kCGImageSourceCreateThumbnailFromImageAlways: true,
                        kCGImageSourceCreateThumbnailWithTransform: true,
                        kCGImageSourceThumbnailMaxPixelSize: size
                    ] as CFDictionary)
                }.value
                if !Task.isCancelled, let loaded { image = UIImage(cgImage: loaded) }
            }
    }
}

struct RecipeTile: View {
    let recipe: Recipe
    let hero: Bool
    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        let wide = hero || typeSize.isAccessibilitySize
        let layout = wide ? AnyLayout(VStackLayout(alignment: .leading, spacing: 12)) :
                            AnyLayout(HStackLayout(alignment: .center, spacing: 15))
        layout {
            RecipeImage(recipe: recipe, hero: wide).frame(width: wide ? nil : 100)
            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    Text(recipe.meal.uppercased()).tracking(1.3)
                    if recipe.favorite {
                        Image(systemName: "heart.fill").accessibilityLabel("Favorite")
                    }
                }.font(.caption.bold()).foregroundStyle(Color.tomato)
                Text(recipe.title).font(.system(wide ? .title2 : .title3, design: .serif, weight: .semibold))
                    .fixedSize(horizontal: false, vertical: true)
                Text([recipe.duration, recipe.mealPrep ? "Meal prep" : recipe.health].joined(separator: "  ·  "))
                    .font(.subheadline).foregroundStyle(.secondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }
}

struct RecipeDetail: View {
    let recipe: Recipe
    let library: Library
    @State private var servingCount: Int
    @State private var checked = Set<Int>()

    init(recipe: Recipe, library: Library) {
        self.recipe = recipe
        self.library = library
        _servingCount = State(initialValue: recipe.portions(library.defaults))
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 18) {
                if !recipe.photo.isEmpty { RecipeImage(recipe: recipe, hero: true) }
                Text(([recipe.meal] + recipe.tags).joined(separator: "  ·  "))
                    .font(.subheadline.weight(.semibold)).foregroundStyle(Color.tomato)
                Text(recipe.title).font(.system(.largeTitle, design: .serif, weight: .semibold))
                Text([recipe.duration, recipe.health, recipe.mealPrep ? "Meal prep" : ""]
                    .filter { !$0.isEmpty }.joined(separator: "  ·  "))
                    .foregroundStyle(.secondary)
                let books = library.cookbooks.filter { recipe.cookbookIds.contains($0.id) }
                if !books.isEmpty {
                    Label(books.map(\.name).joined(separator: ", "), systemImage: "book.closed")
                        .font(.subheadline)
                }
                VStack(alignment: .leading, spacing: 8) {
                    Stepper(value: $servingCount, in: 1...999) {
                        Text(servingCount == 1 ? "1 serving" : "\(servingCount) servings")
                            .font(.headline).monospacedDigit()
                    }
                    if servingCount != recipe.portions(library.defaults) {
                        Button("Reset servings") { servingCount = recipe.portions(library.defaults) }
                            .font(.subheadline.weight(.medium))
                    }
                }
                .padding().background(Color.tomato.opacity(0.08), in: RoundedRectangle(cornerRadius: 16))

                heading("Ingredients")
                if recipe.ingredients.isEmpty { Text("No ingredients listed.").foregroundStyle(.secondary) }
                VStack(spacing: 0) {
                    ForEach(recipe.ingredients.indices, id: \.self) { index in
                        ingredient(recipe.ingredients[index], index: index)
                        Divider()
                    }
                }
                heading("Method")
                if recipe.steps.isEmpty { Text("No steps listed.").foregroundStyle(.secondary) }
                ForEach(recipe.steps.indices, id: \.self) { index in
                    HStack(alignment: .top, spacing: 14) {
                        Text("\(index + 1)").font(.subheadline.bold()).foregroundStyle(Color.tomato)
                            .padding(6).frame(minWidth: 30)
                            .background(Color.tomato.opacity(0.09), in: Capsule())
                            .accessibilityLabel("Step \(index + 1)")
                        Text(recipe.steps[index]).lineSpacing(4).padding(.top, 2)
                    }
                    .accessibilityElement(children: .combine)
                }
                if !recipe.notes.isEmpty {
                    heading("Notes")
                    Text(recipe.notes).lineSpacing(4)
                }
            }
            .padding(20)
        }
        .background(Color.paper)
        .navigationBarTitleDisplayMode(.inline)
    }

    private func heading(_ title: String) -> some View {
        Text(title).font(.system(.title2, design: .serif, weight: .semibold))
            .padding(.top, 8).accessibilityAddTraits(.isHeader)
    }

    private func ingredient(_ item: Ingredient, index: Int) -> some View {
        let done = checked.contains(index)
        let amount = item.measurement(for: servingCount, base: recipe.baseServings)
        return Button {
            if done { checked.remove(index) } else { checked.insert(index) }
        } label: {
            HStack(alignment: .firstTextBaseline, spacing: 12) {
                Image(systemName: done ? "checkmark.circle.fill" : "circle")
                    .foregroundStyle(done ? Color.tomato : .secondary)
                Text("\(Text(amount.isEmpty ? "" : amount + " ").bold())\(item.name)")
                    .strikethrough(done).foregroundStyle(done ? Color.secondary : .primary)
                    .multilineTextAlignment(.leading)
            }
            .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
            .padding(.vertical, 2).contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityValue(done ? "Checked" : "Unchecked")
    }
}
