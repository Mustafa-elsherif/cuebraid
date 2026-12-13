"""Original evidence summaries, topic tags and multilingual training prompts.
See docs/retrieval.md for scope, provenance and maintenance rules.
"""
from typing import NamedTuple


class Note(NamedTuple):
    id: str
    title: str
    path: str
    text: str
    topics: str
    prompts: tuple[str, ...]

    @property
    def url(self) -> str:
        return "https://www.w3.org/WAI/" + self.path


TECH = "WCAG22/Techniques/"
NOTES = (
    Note("H44", "Connect a visible label", TECH + "html/H44",
         "Give the field a unique id and point the visible label’s for attribute "
         "to that id. Confirm the label describes this particular field.",
         "entry choice",
         ("orphan caption next to unlabeled textbox", "associate label for input id",
          "textarea missing label", "dropdown select field lacks a name",
          "checkbox has nearby words", "champ sans étiquette",
          "campo sin etiqueta", "ربط التسمية بالخانة")),
    Note("ARIA14", "Name an otherwise silent control", TECH + "aria/ARIA14",
         "When a visible label is impractical and the role permits naming, use a "
         "short aria-label that communicates purpose. Prefer visible text when possible.",
         "action navigation entry",
         ("provide aria-label", "cannot display visible label",
          "need an invisible name", "no room for wording on icon",
          "etiqueta no visible", "اسم مخفي للزر", "libellé invisible")),
    Note("ARIA16", "Refer to existing text", TECH + "aria/ARIA16",
         "Use aria-labelledby to refer to existing text by id. Check every referenced "
         "element, its wording and the resulting order of the combined name.",
         "entry choice action navigation",
         ("broken labelledby references", "reuse caption with aria-labelledby",
          "combine multiple pieces of text", "dangling id reference",
          "référence absente", "معرف مفقود", "referencia rota")),
    Note("H64", "Identify embedded content", TECH + "html/H64",
         "Give each iframe a title that identifies its contents for navigation. "
         "Verify the embedded document separately.",
         "embed",
         ("frame without title", "embedded map lacks description", "name iframe",
          "video player has no accessible name", "cadre sans titre",
          "marco incrustado", "إطار بدون عنوان")),
    Note("H30", "Describe a destination", TECH + "html/H30",
         "Use link text that tells people where they will go or what will happen. "
         "For an image-only link, the image alternative should convey that purpose.",
         "navigation",
         ("empty link", "anchor missing name", "navigation destination unclear",
          "href with no content", "read more where", "lien vide",
          "enlace vacío", "رابط بلا نص")),
    Note("H37", "Express an image’s meaning", TECH + "html/H37",
         "For informative images, write alt text that preserves the relevant "
         "information in this context. Inspect the image before deciding what to say.",
         "graphic",
         ("missing img alt", "photo conveys information",
          "picture has no description", "informative image text alternative",
          "image sans description", "صورة بلا وصف", "imagen sin texto alternativo")),
    Note("H67", "Skip purely decorative art", TECH + "html/H67",
         "Only after confirming an image adds no meaning or function, use an empty "
         "alt attribute and omit title. Missing alt is different from empty alt.",
         "graphic",
         ("decorative image", "ornamental divider adds no information",
          "purely visual flourish", "ignore spacer graphic", "motif décoratif",
          "imagen decorativa", "صورة للزينة")),
    Note("H36", "Describe an image submitter", TECH + "html/H36",
         "For an input of type image, provide alt text that communicates what "
         "activating the submit control does.",
         "entry action graphic",
         ("input type image", "image submit alternative", "submit form using picture",
          "botón de envío gráfico", "زر إرسال بصورة", "bouton envoi image")),
    Note("SC253", "Keep spoken and visible labels aligned", "WCAG22/Understanding/label-in-name.html",
         "If a control has a visible text label, include those words in the "
         "accessible name. Starting with them can help speech input users.",
         "action entry choice navigation",
         ("label in name mismatch", "voice commands fail",
          "visible words differ from spoken text", "speech recognition cannot activate",
          "commande vocale", "أوامر صوتية", "control por voz")),
    Note("APG-button", "Identify a button’s action", "ARIA/apg/patterns/button/",
         "Name the button for its action. Text inside a button can provide its name. "
         "For an icon-only button, verify the action before supplying an accessible label.",
         "action",
         ("empty button", "unlabeled icon button", "name close button",
          "click action unknown", "button missing accessible name", "bouton sans nom",
          "botón sin nombre", "زر بدون اسم")),
    Note("functional", "Name the function of a graphic", "tutorials/images/functional/",
         "When a graphic is the only content of a control, communicate the action "
         "or target. Do not repeat adjacent text that already communicates it.",
         "graphic navigation action",
         ("clickable logo", "image inside a link", "printer symbol activates print",
          "functional icon picture", "logo cliquable", "شعار قابل للنقر", "logotipo enlazado")),
    Note("placeholder", "Keep instructions available", "tutorials/forms/instructions/",
         "A placeholder can disappear during typing. Supply a persistent label "
         "and keep any essential format instructions available outside the field.",
         "entry",
         ("placeholder only", "hint disappears when typing", "example inside textbox",
          "format instructions vanished", "texte indicatif", "ejemplo temporal", "تلميح يختفي")),
    Note("complex", "Explain detailed visuals", "tutorials/images/complex/",
         "For charts or diagrams, pair a short identifying alternative with "
         "an accessible explanation of the important data and relationships.",
         "graphic",
         ("chart with data", "diagram information", "graph needs long description",
          "infographic trends", "courbe de données", "gráfico de datos", "رسم بياني")),
    Note("H71", "Describe a group of inputs", TECH + "html/H71",
         "Where related fields need a shared question, group them with fieldset "
         "and put that question in the legend. Keep individual control labels.",
         "entry choice",
         ("group radio buttons", "fieldset legend", "related options need shared question",
          "checkbox group", "groupe de cases", "grupo de opciones", "مجموعة خيارات")),
    Note("SC412", "Check the exposed interface", "WCAG22/Understanding/name-role-value.html",
         "Confirm assistive technology can determine each control’s name and role, "
         "can operate supported states and can detect changes to those states.",
         "interactive",
         ("name role value", "state change not exposed", "custom widget semantics",
          "accessible role and status", "état du composant", "estado del control", "حالة العنصر")),
)
