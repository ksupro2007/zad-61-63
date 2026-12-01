from PIL import Image, ImageDraw, ImageFont
import os

folder = r"C:\Users\Lenovo\Desktop\STUDY\разработка веба\project_site\static\images\products"
os.makedirs(folder, exist_ok=True)

# Цвета для разных товаров
colors = [
    ("#a8d8e8", "#1b5e20"),  # голубой/зелёный
    ("#b8e0c8", "#1b5e20"),  # мятный
    ("#ffd1dc", "#8b0000"),  # розовый
    ("#fffacd", "#8b8000"),  # лимонный
    ("#e6e6fa", "#4b0082"),  # лавандовый
    ("#f0e68c", "#556b2f"),  # хаки
    ("#dda0dd", "#8b008b"),  # сливовый
    ("#ff7f50", "#8b0000"),  # коралловый
    ("#87ceeb", "#00008b"),  # небесный
    ("#98fb98", "#006400"),  # бледно-зелёный
    ("#ffb6c1", "#8b0000"),  # светло-розовый
    ("#90ee90", "#006400"),  # светло-зелёный
    ("#d3d3d3", "#000000"),  # серый
    ("#deb887", "#8b4513"),  # песочный
    ("#f5deb3", "#8b4513"),  # пшеничный
]

products = [
    "Набор животных",
    "Белый мишка",
    "Фрукты",
    "Розовый поросёнок",
    "Жёлтый цыплёнок",
    "Облачко",
    "Единорог",
    "Дракон",
    "Кот-самурай",
    "Для неё",
    "Милый сюрприз",
    "Авокадо",
    "Панда",
    "Капибара",
    "Такса",
]

filenames = [
    "animals_set.jpg", "bear.jpg", "fruits.jpg", "pig.jpg", "chick.jpg",
    "cloud.jpg", "unicorn.jpg", "dragon.jpg", "samurai_cat.jpg",
    "for_her.jpg", "cute_surprise.jpg", "avocado.jpg", "panda.jpg",
    "capybara.jpg", "dachshund.jpg",
]

for i, (name, filename) in enumerate(zip(products, filenames)):
    bg_color, text_color = colors[i % len(colors)]
    
    # Создаём картинку 600x400
    img = Image.new('RGB', (600, 400), bg_color)
    draw = ImageDraw.Draw(img)
    
    # Рисуем круг в центре (как заглушка для товара)
    draw.ellipse([150, 50, 450, 350], fill=text_color, outline=bg_color, width=5)
    
    # Пытаемся использовать красивый шрифт, если нет — берём стандартный
    try:
        font = ImageFont.truetype("arial.ttf", 36)
    except:
        font = ImageFont.load_default()
    
    # Рисуем текст
    bbox = draw.textbbox((0, 0), name, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]
    x = (600 - text_width) / 2
    y = (400 - text_height) / 2
    draw.text((x, y), name, fill=bg_color, font=font)
    
    # Сохраняем
    path = os.path.join(folder, filename)
    img.save(path, 'JPEG', quality=85)
    print(f"✅ {filename}")

print("\n🎉 Готово! Все 15 картинок созданы.")