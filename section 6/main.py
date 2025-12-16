import re
from fastapi import FastAPI
from pydantic import BaseModel, Field
from bs4 import BeautifulSoup

app = FastAPI(title="Inbox Detox")


class EmailIn(BaseModel):
    subject: str = ""
    sender: str = ""
    date: str = ""
    body_html: str | None = None
    body_text: str | None = None
    max_bullets: int = Field(default=5, ge=3, le=10)


def html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.descompose()
    text = soup.get_text("\n")

    return text


def normalize_text(text: str) -> str:
    text = text.replace("\r", "")  # \r\n -> \n
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def extract_links(text: str) -> list[str]:
    urls = re.findall(r"https?://[^\s)>\]]+", text)
    cleaned = []
    for url in urls:
        cleaned.append(url.rstrip(".,;:!?"))

    seen = set()
    out = []

    for url in cleaned:
        if url not in seen:
            seen.add(url)
            out.append(url)

    return out[:10]


def extract_action_items(text: str) -> list[str]:
    triggers = [
        "por favor", "favor", "responde", "responder", "confirmar", "confirma",
        "envía", "enviar", "adjunta", "adjuntar", "pagar", "pago",
        "revisar", "revisa", "agendar", "agenda", "asistir", "asiste",
        "firma", "firmar", "aprobar", "aprueba"
    ]

    items = []

    for line in text.splitlines():
        line = line.strip()
        if len(line) < 8:
            continue
        lower = line.lower()

        if any(trigger in lower for trigger in triggers):
            if len(line) > 160:
                line = line[:157] + "..."

            items.append(line)

    seen = set()
    out = []

    for item in items:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            out.append(item)

    return out[:8]


def guess_priority(subject: str, text: str) -> str:
    complete_message = (subject + " " + text).lower()
    urgent_words = ["urgente", "asap", "hoy", "inmediato",
                    "último aviso", "venc", "vencimiento"]
    medium_words = ["mañana", "esta semana", "pendiente", "recordatorio"]
    if any(key in complete_message for key in urgent_words):
        return "high"

    if any(key in complete_message for key in medium_words):
        return "medium"

    return "low"


def simple_summary(text: str, max_bullets: int) -> list[str]:
    parts = [p.strip()
             for p in re.split(r"\n\s*\n", text) if len(p.strip()) > 40]

    if not parts:
        lines = [line.strip()
                 for line in text.splitlines() if len(line.strip()) > 25]
        parts = lines

    bullets = []

    for part in parts[:max_bullets]:
        part = re.sub(r"\s+", " ", part)
        if len(part) > 170:
            part = part[:167] + "..."
        bullets.append(part)

    if not bullets:
        bullets = ["No pude generar resumen (correo vacío o muy corto)."]

    return bullets[:max_bullets]


@app.post("/email/detox")
def detox(payload: EmailIn):
    raw_text = payload.body_text or ""

    if payload.body_html:
        raw_text = html_to_text(payload.body_html)

    text = normalize_text(raw_text)
    links = extract_links(text)
    actions = extract_action_items(text)
    priority = guess_priority(payload.subject, text)
    summary = simple_summary(text, payload.max_bullets)

    return {
        "subject": payload.subject,
        "sender": payload.sender,
        "date": payload.date,
        "priority": priority,
        "summary": summary,
        "action_items": actions,
        "links": links,
        "chars": len(text),
        "words": len(text.split())
    }
