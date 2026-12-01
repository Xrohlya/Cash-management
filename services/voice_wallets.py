"""Extract explicit wallet mentions before parsing spoken amounts/categories."""
import re


def extract_voice_wallet(text, accounts=()):
    text = text.casefold().replace("ё", "е")
    matches = []
    options = [
        (r"(?:с|со|из)\s+накопительн(?:ого|ый)\s+счета", "savings", "Накопления"),
        (r"(?:с|со|из)\s+(?:счета\s+)?накоплени[йя]", "savings", "Накопления"),
        (r"(?:с|со|из)\s+основного(?:\s+счета)?", "main", "Основной"),
        (r"(?:с|со|из)\s+счета\s+основной", "main", "Основной"),
    ]
    for row in accounts:
        name = row["name"].casefold().replace("ё", "е")
        options.append((r"(?:с|со|из)\s+счета\s+[«\"“]?" + re.escape(name) + r"[»\"”]?(?=\s*(?:$|[,.!?]|(?:потратил[аи]?|расход|купил[аи]?|заплатил[аи]?|оплатил[аи]?|на|за|сегодня)\b))",
                        f"account:{row['id']}", row["name"]))
    for pattern, wallet, label in options:
        for match in re.finditer(r"(?<!\w)(?:" + pattern + r")(?!\w)", text):
            matches.append((match.start(), match.end(), wallet, label))
    # Longest account name wins at the same position; two mentions are ambiguous.
    selected = []
    for match in sorted(matches, key=lambda x: (x[0], -x[1])):
        if selected and match[:2] == selected[-1][:2] and match[2] != selected[-1][2]:
            raise ValueError("Название счёта неоднозначно. Переименуй дополнительный счёт или выбери его в Mini App.")
        if not selected or match[0] >= selected[-1][1]:
            selected.append(match)
    if len(selected) > 1:
        raise ValueError("Укажи только один счёт для одного расхода.")
    if not selected:
        return text, "main", "Основной", False
    start, end, wallet, label = selected[0]
    clean = " ".join((text[:start] + " " + text[end:]).strip(" ,.!?").split())
    return clean, wallet, label, True
