from fastapi import FastAPI, Form
from fastapi.responses import Response
from twilio.twiml.messaging_response import MessagingResponse
import re
from datetime import datetime

app = FastAPI(title="Solvang WhatsApp Bot")
@app.get("/health")
def health():
    return {"status": "ok"}

# -------------------------
# Memoria simple en RAM
# -------------------------
sessions = {}

# -------------------------
# Helpers
# -------------------------
def norm(text: str) -> str:
    return (text or "").strip().lower()

def get_session(user: str):
    if user not in sessions:
        sessions[user] = {"step": "ask_dates", "data": {}}
    return sessions[user]

def reset_session(user: str):
    sessions[user] = {"step": "ask_dates", "data": {}}

# -------------------------
# Validaciones
# -------------------------
MAX_DATE = datetime(2026, 3, 7)
MAX_PERSONAS = 6

def extract_dates(text: str):
    """
    Busca fechas tipo 10/2, 10-02, 10/02/2026
    Devuelve lista de datetime
    """
    matches = re.findall(r"(\d{1,2})[\/\-](\d{1,2})(?:[\/\-](\d{2,4}))?", text)
    dates = []
    for d, m, y in matches:
        year = int(y) if y else 2026
        try:
            dates.append(datetime(year, int(m), int(d)))
        except:
            pass
    return dates

def dates_within_season(text: str):
    dates = extract_dates(text)
    if not dates:
        return True  # no parseamos → dejamos pasar
    return all(d <= MAX_DATE for d in dates)

def parse_people(text: str):
    m = re.search(r"\d+", text)
    if not m:
        return None
    n = int(m.group())
    if 1 <= n <= MAX_PERSONAS:
        return n
    return "excede"

def parse_preference(text: str):
    t = norm(text)

    if t in ["1", "mono", "monoambiente", "1 amb", "1 ambiente"]:
        return "monoambiente"
    if t in ["2", "2 amb", "2amb", "dos", "2 ambientes"]:
        return "2 amb"
    if t in ["3", "3 amb", "3amb", "tres", "3 ambientes"]:
        return "3 amb"
    if any(x in t for x in ["cualquiera", "da igual", "indistinto"]):
        return "cualquiera"

    return None

def parse_yes_no(text: str):
    t = norm(text)
    if t in ["si", "sí", "s", "ok", "dale", "confirmo"]:
        return True
    if t in ["no", "n", "nop"]:
        return False
    return None

def parse_mascota(text: str):
    t = norm(text)
    if t.startswith("1") or "no" in t:
        return "no"
    if t.startswith("2") or "peque" in t:
        return "pequeña"
    if t.startswith("3") or "med" in t:
        return "mediana"
    return None

# -------------------------
# Mensajes
# -------------------------
def ask_dates_msg():
    return (
        "👋 ¡Hola! Soy el bot de Solvang.\n\n"
        "Para cotizar necesito:\n"
        "1️⃣ Fechas\n"
        "2️⃣ Cantidad de personas\n"
        "3️⃣ Tipo de depto\n\n"
        "📅 ¿Qué fechas buscás?\n"
        "Ej: 10/2 al 15/2\n\n"
        "ℹ️ Trabajamos durante la temporada de verano, hasta el 7 de marzo."
    )

def ask_people_msg():
    return "👥 ¿Cuántas personas serían? (máx. 6 por departamento)"

def ask_pref_msg():
    return (
        "🏡 ¿Qué tipo de depto preferís?\n"
        "1️⃣ Monoambiente\n"
        "2️⃣ 2 ambientes\n"
        "3️⃣ 3 ambientes\n"
        "4️⃣ Cualquiera"
    )

def confirm_msg(data):
    return (
        "🔍 Confirmame si está bien:\n\n"
        f"📅 Fechas: {data.get('fechas')}\n"
        f"👥 Personas: {data.get('personas')}\n"
        f"🏡 Preferencia: {data.get('preferencia')}\n\n"
        "Respondé **SI** para avanzar o decime qué querés cambiar."
    )

def ask_mascota_msg():
    return (
        "🐶 ¿Vienen con mascota?\n"
        "1️⃣ No\n"
        "2️⃣ Sí, pequeña\n"
        "3️⃣ Sí, mediana"
    )

def done_msg():
    return (
        "✅ Perfecto. Ya tengo todo.\n\n"
        "Ahora armamos la cotización final y disponibilidad.\n"
        "👤 Si querés hablar con una persona escribí **humano**.\n"
        "🔁 Nueva consulta: **reset**."
    )

def human_msg():
    return (
        "👤 Te derivo a una persona del equipo.\n"
        "Si querés, dejá algún comentario adicional."
    )

# -------------------------
# Webhook
# -------------------------
@app.post("/twilio/whatsapp")
def twilio_whatsapp(
    From: str = Form(...),
    Body: str = Form(...),
):
    user = From
    msg = Body.strip()
    s = get_session(user)
    data = s["data"]

    # comandos globales
    if norm(msg) == "reset":
        reset_session(user)
        reply = ask_dates_msg()

    elif norm(msg) == "humano":
        s["step"] = "human"
        reply = human_msg()

    else:
        step = s["step"]

        if step == "ask_dates":
            if not dates_within_season(msg):
                reply = (
                    "🙏 Gracias por tu consulta.\n\n"
                    "Actualmente trabajamos hasta el **7 de marzo**.\n"
                    "Si querés, te derivo con una persona para verlo en detalle.\n\n"
                )
            else:
                data["fechas"] = msg
                s["step"] = "ask_people"
                reply = ask_people_msg()

        elif step == "ask_people":
            n = parse_people(msg)
            if n == "excede":
                reply = "⚠️ El máximo por departamento es **6 personas**.\n¿Podés indicarme un número válido?"
            elif n is None:
                reply = "Decime solo el número de personas (ej: 4)."
            else:
                data["personas"] = n
                s["step"] = "ask_pref"
                reply = ask_pref_msg()

        elif step == "ask_pref":
            pref = parse_preference(msg)
            if not pref:
                reply = "No lo entendí 😅 Respondé con 1, 2, 3 o 4."
            else:
                data["preferencia"] = pref
                s["step"] = "confirm"
                reply = confirm_msg(data)

        elif step == "confirm":
            yn = parse_yes_no(msg)
            if yn:
                s["step"] = "ask_mascota"
                reply = ask_mascota_msg()
            elif yn is False:
                reply = "Decime qué querés cambiar (fechas / personas / preferencia)."
            else:
                reply = "Respondé **SI** para avanzar o decime qué cambiar."

        elif step == "ask_mascota":
            m = parse_mascota(msg)
            if not m:
                reply = "Respondé 1, 2 o 3 por favor."
            else:
                data["mascota"] = m
                s["step"] = "done"
                reply = done_msg()

        elif step == "human":
            data.setdefault("mensajes_extra", []).append(msg)
            reply = "👍 Perfecto, ya lo dejo anotado."

        else:
            reset_session(user)
            reply = ask_dates_msg()

    twiml = MessagingResponse()
    twiml.message(reply)
    return Response(str(twiml), media_type="application/xml")
