"""Local specificity ranking. Training data is original, fixed and independent of users."""
from functools import lru_cache
import re
import unicodedata

import numpy as np


# Short action and destination descriptions versus instructions without a target.
# These phrases teach specificity, not whether any description is factually true.
SPECIFIC = (
    "Print receipt", "Choose a shipping address", "Book ferry tickets", "Undo",
    "Discard unsent draft", "Sign in", "Billing history", "Return to invoices",
    "Find a pharmacy", "Emergency contacts", "Start recording", "Add a person",
    "Search", "Open navigation", "Remove this row", "Show order details",
    "Read more about the museum", "Dismiss", "Refresh", "Messages", "Account",
    "End session", "Previous month", "Get the agenda", "Cancel reservation",
    "Télécharger la facture", "Mon panier", "Fermer", "Buscar vivienda",
    "Crear una cuenta", "Pedidos", "عرض الفاتورة", "الصفحة الرئيسية", "حذف",
    "查看订单", "Zurück zur Übersicht", "Drucken", "次のページ",
)
VAGUE = (
    "Click", "Tap here", "Click this", "Please click here", "Click for more",
    "Press", "Press here", "Tap", "More info", "Read more", "Find out more",
    "See more", "Learn more", "Go", "Go here", "Here", "This", "Choose this",
    "Item", "Information", "Details", "More", "Button", "Button 2", "Icon",
    "Untitled", "Link", "New link", "Action", "Image", "Test", "Tooltip",
    "En savoir plus", "Cliquez ici", "Ici", "Más información", "Haz clic aquí",
    "Aquí", "Ver más", "هنا", "اضغط هنا", "المزيد", "انقر هنا", "点击这里",
    "Hier klicken", "Mehr", "こちら",
)


def words(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())


def features(tokens):
    return {**{"w:" + t: 1. for t in tokens},
            **{"p:" + " ".join(pair): .7 for pair in zip(tokens, tokens[1:])},
            "len": min(4, len(tokens)) / 3,
            "width": min(20, sum(map(len, tokens))) / 10,
            "digits": float(any(t.isdecimal() for t in tokens)),
            "bias": 1.}


@lru_cache(maxsize=1)
def weights():
    """L2-regularized binary logistic regression with a fixed full-batch schedule."""
    rows = [features(words(s)) for s in SPECIFIC + VAGUE]
    vocab = sorted(set().union(*rows))
    x = np.array([[row.get(t, 0.) for t in vocab] for row in rows])
    y = np.arange(len(rows)) < len(SPECIFIC)
    w = np.zeros(len(vocab))
    for _ in range(240):
        w += .15 * (x.T @ (y - 1 / (1 + np.exp(-(x @ w)))) - .35 * w)
    return dict(zip(vocab, w))


def score(value):
    terms = features(words(value))
    model = weights()
    return sum(model.get(t, 0.) * value for t, value in terms.items())


def choose(finding):
    """Require a single plausible choice. Never infer unseen image purpose."""
    choices = list(finding["edits"])
    if not choices or finding["kind"] == "image":
        return "", "No safe source edit or image purpose requires human review."
    if len(choices) == 1 and finding["origins"][choices[0]] == "adjacent label":
        return choices[0], "One adjacent visible label. Confirm its association."
    if finding["kind"] not in {"link", "button"} and len(choices) > 1:
        return "", "Multiple possible names. Check the intended meaning."
    ranked = sorted(((score(s), s) for s in choices), reverse=True)
    best, value = ranked[0]
    if best <= 0 or not any(c.isalpha() for c in value):
        return "", "The offline classifier found no sufficiently specific wording."
    if len(ranked) > 1 and ranked[1][0] > -.7:
        return "", "Another cue may be meaningful. Resolve the conflict manually."
    return value, "Offline ranking favors this " + finding["origins"][value] + (
        " over generic wording. " if len(ranked) > 1 else ". "
    ) + "Confirm the intended purpose."
