import re
from dataclasses import dataclass, field
from datetime import date
from typing import Optional, Dict, Tuple

# --- Estado en memoria (por número) ---
# OJO: esto se borra si reiniciás uvicorn. Para hoy alcanza perfecto.
STATE: Dict[str, "Conversation"] = {}


@dataclass
class Conversation:
    step: str = "start"
    checkin: Optional[str] = None   # por ahora string, luego lo pasamos a date
    checkout: Optional[str] = None
    guests: Optional[int] = None
    unit_pref: Optional[str] = None  # "2amb", "3amb", "cualquiera"


def normalize(text: str) -> str:
    return (text or "").strip().lower()


def parse_guests(text: str) -> Optional[int]:
    # Busca un número 1-20 en el mensaje
    m = re.search(r"\b([1-9]|1[0-9]|20)\b", text)
    if not m:
        return None
    return int(m.group(1))


def parse_dates_simple(text: str) -> Optional[Tuple[str, str]]:
    """
    Parser MUY simple para hoy:
    - Acepta formatos tipo: "10/2 al 15/2", "10-02 a 15-02", "10 al 15 feb"
    - Devuelve strings, no valida calendario a fondo.
    """
    t = normalize(text)

    # Caso 10/2 al 15/2  (o 10-2 a 15-2)
    m = re.search(r"(\d{1,2})[\/\-](\d{1,2})\s*(al|a|\-)\s*(\d{1,2})[\/\-](\d{1,2})", t)
    if m:
        d1, m1, _, d2, m2 = m.groups()
        return (f"{d1.zfill(2)}/{m1.zfill(2)}", f"{d2.zfill(2)}/{m2.zfill(2)}")

    # Caso "10 al 15 feb" o "10 a 15 febrero"
    m = re.search(r"\b(\d{1,2})\s*(al|a|\-)\s*(\d{1,2})\s*(ene|enero|feb|febrero|mar|marzo|abr|abril|may|mayo|jun|junio|jul|julio|ago|agosto|sep|septiembre|oct|octubre|nov|noviembre|dic|diciembre)\b", t)
    if m:
        d1, _, d2, mon = m.groups()
        mon_map = {
            "ene":"01","enero":"01",
            "feb":"02","febrero":"02",
            "mar":"03","marzo":"03",
            "abr":"04","abril":"04",
            "may":"05","mayo":"05",
            "jun":"06","junio":"06",
            "jul":"07","julio":"07",
            "ago":"08","agosto":"08",
            "sep":"09","septiembre":"09",
            "oct":"10","octubre":"10",
            "nov":"11","noviembre":"11",
            "dic":"12","diciembre":"12",
        }
        mm = mon_map[mon]
        return (f"{d1.zfill(2)}/{mm}", f"{d2.zfill(2)}/{mm}")

    return None


def get_or_create_conv(user_id: str) -> Conversation:
    if user_id not in STATE:
        STATE[user_id] = Conversation()
    return STATE[user_id]


def reset_conv(user_id: str) -> None:
    STATE.pop(user_id, None)


def handle_message(user_id: str, text: str) -> str:
    t = normalize(text)

    # Comandos rápidos
    if t in {"reset", "reiniciar", "/reset"}:
        reset_conv(user_id)
        return "Listo ✅ reinicié la conversación. ¿Para qué fechas querés reservar?"

    conv = get_or_create_conv(user_id)

    # SALUDO / START
    if conv.step == "start":
        conv.step = "ask_dates"
        return (
            "👋 ¡Hola! Soy el bot de Solvang.\n\n"
            "Para cotizar necesito 3 datos.\n"
            "1) Fechas (check-in y check-out)\n"
            "2) Cantidad de personas\n"
            "3) Preferencia de depto (2 amb / 3 amb / cualquiera)\n\n"
            "Arranquemos: ¿qué fechas buscás? (ej: 10/2 al 15/2)"
        )

    # PEDIR FECHAS
    if conv.step == "ask_dates":
        dates = parse_dates_simple(t)
        if not dates:
            return "No llegué a leer las fechas 😅. Mandame algo tipo: *10/2 al 15/2* o *10 al 15 feb*."
        conv.checkin, conv.checkout = dates
        conv.step = "ask_guests"
        return f"Perfecto. Fechas: {conv.checkin} al {conv.checkout} ✅\n\n¿Cuántas personas serían? (número)"

    # PEDIR PERSONAS
    if conv.step == "ask_guests":
        guests = parse_guests(t)
        if guests is None:
            return "Decime la cantidad con un número (ej: 2, 4, 6)."
        conv.guests = guests
        conv.step = "ask_unit"
        return "Genial. ¿Preferís *2 amb*, *3 amb* o *cualquiera*?"

    # PREFERENCIA
    if conv.step == "ask_unit":
        if "2" in t and "amb" in t:
            conv.unit_pref = "2 amb"
        elif "3" in t and "amb" in t:
            conv.unit_pref = "3 amb"
        elif t in {"cualquiera", "da igual", "me da igual", "indistinto"}:
            conv.unit_pref = "cualquiera"
        else:
            return "Te leo, pero necesito una opción: *2 amb*, *3 amb* o *cualquiera*."

        conv.step = "confirm"
        return (
            "Listo 🙌 Confirmame si está bien:\n"
            f"- Fechas: {conv.checkin} al {conv.checkout}\n"
            f"- Personas: {conv.guests}\n"
            f"- Preferencia: {conv.unit_pref}\n\n"
            "Respondé *sí* para avanzar o *no* para corregir."
        )

    # CONFIRMAR
    if conv.step == "confirm":
        if t in {"si", "sí", "dale", "ok", "confirmo", "correcto"}:
            conv.step = "done"
            return (
                "✅ Perfecto. Ya tengo los datos.\n\n"
                "Próximo paso: armo una cotización automática.\n"
                "Por ahora (modo demo), decime si tenés algún detalle extra:\n"
                "- ¿Con cochera?\n"
                "- ¿Con mascota?\n"
                "- ¿Alguna preferencia de ubicación?"
            )
        if t in {"no", "nop", "incorrecto"}:
            conv.step = "ask_dates"
            conv.checkin = conv.checkout = None
            conv.guests = None
            conv.unit_pref = None
            return "Dale, lo corregimos. Empecemos de nuevo: ¿qué fechas buscás? (ej: 10/2 al 15/2)"
        return "Respondeme *sí* o *no* así avanzamos 🙂"

    # DONE
    if conv.step == "done":
        return (
            "Anotado ✅\n"
            "Esto después lo vamos a usar para cotizar y/o derivar a una persona.\n\n"
            "Si querés empezar otra consulta: escribí *reset*."
        )

    # Fallback
    conv.step = "ask_dates"
    return "Me perdí un poco 😅. ¿Qué fechas buscás? (ej: 10/2 al 15/2)"
