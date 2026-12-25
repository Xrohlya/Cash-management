import re

CATEGORY_ALIASES = {
    "еда": "Еда",
    "продукты": "Еда",
    "продукты питания": "Еда",
    "питание": "Еда",
    "обед": "Еда",
    "ужин": "Еда",
    "завтрак": "Еда",
    "кафе": "Кафе",
    "кофейня": "Кафе",
    "ресторан": "Кафе",
    "доставка": "Кафе",
    "сигареты": "Сигареты",
    "сигарета": "Сигареты",
    "сиги": "Сигареты",
    "бензин": "Бензин",
    "топливо": "Бензин",
    "заправка": "Бензин",
    "такси": "Такси",
    "магазин": "Магазин",
    "аптека": "Здоровье",
    "лекарства": "Здоровье",
    "транспорт": "Транспорт",
    "метро": "Транспорт",
    "подписка": "Подписки",
    "подписки": "Подписки",
    "ai": "Подписки",
    "кредит": "Кредиты",
    "ипотека": "Кредиты",
    "жкх": "Дом и связь",
    "коммуналка": "Дом и связь",
    "интернет": "Дом и связь",
    "телефон": "Дом и связь",
    "одежда": "Одежда",
    "развлечения": "Развлечения",
    "расход": "Разное",
    "разное": "Разное",
    "прочее": "Разное",
}


def normalize_new_expense_category(description):
    from services.text_matching import category_suggestion

    explicit = " ".join((description or "").casefold().split())
    if explicit in {"интернет","связь","телефон","квартира"}:
        return explicit.capitalize()
    category = normalize_expense_category(description)
    if category in CATEGORY_ALIASES.values():
        return category
    return category_suggestion(category, CATEGORY_ALIASES) or category


def normalize_expense_category(description: str) -> str:
    value = " ".join((description or "").strip().split())
    if not value:
        return "Расход"
    value = re.sub(r"^[\W_]+|[\W_]+$", "", value, flags=re.UNICODE).strip()
    if not value:
        return "Разное"
    key = value.casefold()
    if key in CATEGORY_ALIASES:
        return CATEGORY_ALIASES[key]
    tokens = re.findall(r"[a-zа-яё0-9]+", key)
    token_categories = {CATEGORY_ALIASES[token] for token in tokens if token in CATEGORY_ALIASES}
    if tokens and len(token_categories) == 1 and all(token in CATEGORY_ALIASES for token in tokens):
        return token_categories.pop()
    keyword_categories = {
        "Еда": ("пятероч", "перекрест", "магнит", "лента", "ашан", "вкусвилл", "дикси", "продукт"),
        "Кафе": ("кафе", "ресторан", "бар", "столов", "кофейн", "доставка еды"),
        "Бензин": ("бензин", "топливо", "заправ", "азс", "газпромнефть", "лукойл", "роснефть"),
        "Такси": ("такси", "яндекс го", "uber", "ситимобил"),
        "Сигареты": ("сигарет", "табак", "вейп", "vape"),
        "Здоровье": ("аптек", "лекар", "врач", "анализ", "стоматолог"),
        "Транспорт": ("метро", "автобус", "проезд", "транспорт", "электричк"),
        "Подписки": ("подписк", "яндекс плюс", "icloud", "netflix", "spotify", "оплата ai", "openai", "chatgpt"),
        "Кредиты": ("кредит", "ипотек", "рассрочк", "заём", "займ"),
        "Дом и связь": ("жкх", "коммунал", "электричеств", "квартплат", "интернет", "мобильн", "телефон"),
        "Одежда": ("одежд", "обув", "куртк", "футболк", "брюк", "джинс"),
        "Развлечения": ("кино", "театр", "игр", "концерт", "развлеч"),
    }
    for category, keywords in keyword_categories.items():
        if any(keyword in key for keyword in keywords):
            return category
    return value[:1].upper() + value[1:]

