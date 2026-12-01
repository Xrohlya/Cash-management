"""Conservative parsing of a single spoken operation."""
import re
from decimal import Decimal
from services.categories import normalize_new_expense_category
from services.parser import looks_like_income
from services.voice_wallets import extract_voice_wallet

ONES = dict(zip("ноль один два три четыре пять шесть семь восемь девять десять одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать семнадцать восемнадцать девятнадцать".split(), range(20)))
ONES.update(одна=1, одну=1, две=2)
TENS = dict(zip("двадцать тридцать сорок пятьдесят шестьдесят семьдесят восемьдесят девяносто".split(), range(20, 100, 10)))
HUNDREDS = dict(zip("сто двести триста четыреста пятьсот шестьсот семьсот восемьсот девятьсот".split(), range(100, 1000, 100)))
NUMBERS = ONES | TENS | HUNDREDS
SCALES = {"тысяча": 1000, "тысячи": 1000, "тысяч": 1000, "миллион": 1000000, "миллиона": 1000000, "миллионов": 1000000}


def words_amount(words):
    total = group = 0
    previous = 1000
    last_scale = float("inf")
    for word in words:
        if word in SCALES:
            scale = SCALES[word]
            if scale >= last_scale:
                raise ValueError("Неоднозначная сумма. Напиши её цифрами.")
            total += (group or 1) * scale
            group, previous, last_scale = 0, 1000, scale
        else:
            value = int(word) if word.isdigit() else NUMBERS[word]
            rank = 100 if value >= 100 else 10 if value >= 20 else 1
            if rank >= previous:
                raise ValueError("Неоднозначная сумма. Напиши её цифрами.")
            group += value
            previous = rank
    return total + group


def parse_voice_operation(text, accounts=()):
    text = text.casefold().replace("ё", "е").strip(" .!?")
    text, wallet, wallet_label, explicit_wallet = extract_voice_wallet(text, accounts)
    if re.search(r"\b(возврат\w*|вернул\w*|перев\w*|накоп\w*|отлож\w*|счет\w*|вчера|завтра|позавчера|копе\w*)\b|\b(?:с|со|из)\s+(?:карт\w*|кошель\w*)\b|[-−%]", text):
        raise ValueError("Не удалось однозначно определить операцию или счёт. Укажи точное название счёта. Для возвратов, переводов, других дат и копеек используй текст или Mini App.")
    token = r"\d+(?:[.,]\d{1,2})?|[а-яa-z]+"
    tokens = re.findall(token, text)
    runs = []
    for i, word in enumerate(tokens):
        if word in NUMBERS or word in SCALES or word[0].isdigit():
            if runs and runs[-1][-1] == i - 1:
                runs[-1].append(i)
            else:
                runs.append([i])
    if len(runs) != 1:
        raise ValueError("Назови одну операцию и одну сумму, например: потратил 450 рублей на продукты.")
    run = runs[0]
    parts = [tokens[i] for i in run]
    if any(p in SCALES for p in parts) and all(p in NUMBERS or p in SCALES or (p.isdigit() and int(p) < 1000) for p in parts):
        amount = Decimal(words_amount(parts))
    elif any(p[0].isdigit() for p in parts):
        if not all(p.isdigit() for p in parts) and len(parts) != 1:
            raise ValueError("Сумма неоднозначна. Напиши её цифрами.")
        # A spaced numeric amount must use groups of exactly three digits.
        if len(parts) > 1 and (len(parts[0]) > 3 or any(len(p) != 3 for p in parts[1:])):
            raise ValueError("Сумма неоднозначна. Напиши её цифрами.")
        amount = Decimal("".join(parts).replace(",", "."))
    else:
        amount = Decimal(words_amount(parts))
    if not 0 < amount <= 10000000:
        raise ValueError("Не разобрал положительную сумму. Напиши её текстом.")
    rest = " ".join(w for i, w in enumerate(tokens) if i not in run)
    kind = "income" if looks_like_income(text) else "expense"
    if kind == "income" and explicit_wallet:
        raise ValueError("Доход голосом поступает на основной счёт. Другой счёт можно указать только для расхода.")
    if kind == "expense" and not re.match(r"^(потратил[аи]?|расход|купил[аи]?|заплатил[аи]?|оплатил[аи]?)\b", text):
        raise ValueError("Начни с «потратил» или «получил» и назови сумму.")
    rest = re.sub(r"\b(рублей|рубля|рубль|руб|сегодня)\b", " ", rest)
    rest = re.sub(r"^(получил[аи]?|зарплата|доход|пришл[ао]|получение|потратил[аи]?|расход|купил[аи]?|заплатил[аи]?|оплатил[аи]?)\b", "", rest).strip()
    rest = re.sub(r"^(на|за|от|из)\s+", "", rest).strip()
    if kind == "expense" and rest == "еду":
        rest = "еда"
    return {"kind": kind, "amount": float(amount),
            "wallet": wallet, "wallet_label": wallet_label,
            "description": normalize_new_expense_category(rest or "Разное") if kind == "expense" else (rest or "Доход"),
            "source_hint": rest if kind == "income" else ""}
