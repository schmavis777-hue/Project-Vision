"""Beispiel-Plugin. Nach ~/.vision/plugins/ kopieren – Vision lädt es beim Start automatisch."""

import random

from vision.tools import tool


@tool
def wuerfeln(seiten: int = 6, anzahl: int = 1) -> str:
    """Würfelt mit einem oder mehreren Würfeln.

    Args:
        seiten: Seiten pro Würfel
        anzahl: Anzahl Würfel
    """
    wuerfe = [random.randint(1, seiten) for _ in range(max(1, min(anzahl, 20)))]
    return f"Gewürfelt: {wuerfe} (Summe {sum(wuerfe)})"


@tool(risky=True, summary=lambda a: f"Licht {a.get('raum')} → {a.get('an')}")
def licht(raum: str, an: bool) -> str:
    """Schaltet das Licht in einem Raum (Beispiel für eine Aktion mit Bestätigung).

    Args:
        raum: z. B. Wohnzimmer
        an: True = an, False = aus
    """
    # hier z. B. Home Assistant per httpx ansprechen
    return f"Licht im {raum} ist jetzt {'an' if an else 'aus'}."
