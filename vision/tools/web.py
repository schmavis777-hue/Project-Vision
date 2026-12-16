"""Internet: Websuche, Webseiten lesen, Wetter – alles ohne API-Key."""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from typing import Any

import httpx

from ..config import settings
from . import tool

_UA = {"User-Agent": "Mozilla/5.0 (Vision Assistant) AppleWebKit/537.36 Chrome/131 Safari/537.36"}


@tool
async def web_search(query: str, max_results: int = 6) -> list[dict[str, str]] | str:
    """Sucht im Internet nach aktuellen Informationen (News, Preise, Fakten, Öffnungszeiten, Ereignisse).

    Args:
        query: Suchanfrage
        max_results: Anzahl Treffer (1-10)
    """
    n = max(1, min(int(max_results), 10))
    if settings.tavily_key:
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post("https://api.tavily.com/search",
                             json={"api_key": settings.tavily_key, "query": query, "max_results": n,
                                   "include_answer": True})
            if r.status_code == 200:
                data = r.json()
                out = [{"title": x.get("title", ""), "url": x.get("url", ""), "snippet": x.get("content", "")[:400]}
                       for x in data.get("results", [])]
                if data.get("answer"):
                    out.insert(0, {"title": "Kurzantwort", "url": "", "snippet": data["answer"]})
                return out
    try:
        from ddgs import DDGS
    except ImportError:
        return "Websuche nicht verfügbar: pip install ddgs"
    import asyncio

    def _search() -> list[dict[str, Any]]:
        return list(DDGS().text(query, max_results=n))

    try:
        results = await asyncio.to_thread(_search)
    except Exception as exc:  # noqa: BLE001
        return f"Suche fehlgeschlagen: {exc}"
    return [{"title": r.get("title", ""), "url": r.get("href", ""), "snippet": r.get("body", "")} for r in results]


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "aside", "iframe"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "tr", "section", "article"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in self.SKIP:
            self.skip += 1
        if tag == "title":
            self._in_title = True
        if tag in self.BLOCK:
            self.parts.append("\n")
        if tag in {"h1", "h2", "h3"}:
            self.parts.append("## ")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)


def html_to_text(raw: str) -> tuple[str, str]:
    p = _TextExtractor()
    try:
        p.feed(raw)
    except Exception:  # noqa: BLE001
        pass
    text = html.unescape("".join(p.parts))
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return p.title.strip(), text


@tool
async def read_webpage(url: str, max_chars: int = 10000) -> str:
    """Öffnet eine Webseite und liefert ihren lesbaren Text (z. B. um einen Suchtreffer genauer zu lesen).

    Args:
        url: vollständige URL
        max_chars: maximale Länge
    """
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers=_UA) as c:
        r = await c.get(url)
    ctype = r.headers.get("content-type", "")
    if "html" not in ctype and "text" not in ctype:
        return f"Kein Textinhalt ({ctype})."
    title, text = html_to_text(r.text) if "html" in ctype else ("", r.text)
    text = text[:max_chars] + ("\n…(gekürzt)" if len(text) > max_chars else "")
    return f"# {title}\nQuelle: {r.url}\n\n{text}"


_WMO = {0: "klar", 1: "überwiegend klar", 2: "teils bewölkt", 3: "bedeckt", 45: "Nebel", 48: "Reifnebel",
        51: "leichter Niesel", 53: "Niesel", 55: "starker Niesel", 61: "leichter Regen", 63: "Regen",
        65: "starker Regen", 66: "gefrierender Regen", 67: "gefrierender Regen", 71: "leichter Schneefall",
        73: "Schneefall", 75: "starker Schneefall", 77: "Schneegriesel", 80: "Regenschauer", 81: "Regenschauer",
        82: "heftige Schauer", 85: "Schneeschauer", 86: "Schneeschauer", 95: "Gewitter", 96: "Gewitter mit Hagel",
        99: "Gewitter mit Hagel"}


@tool
async def get_weather(location: str = "", days: int = 3) -> dict[str, Any] | str:
    """Aktuelles Wetter und Vorhersage für einen Ort (Open-Meteo, kostenlos).

    Args:
        location: Stadt oder Ort; leer = Heimatstadt des Nutzers
        days: Vorhersagetage (1-7)
    """
    place = location or settings.home_city
    if not place:
        return "Welcher Ort? (Tipp: VISION_HOME_CITY in der .env setzen)"
    async with httpx.AsyncClient(timeout=12) as c:
        geo = (await c.get("https://geocoding-api.open-meteo.com/v1/search",
                           params={"name": place, "count": 1, "language": "de"})).json()
        if not geo.get("results"):
            return f"Ort '{place}' nicht gefunden."
        g = geo["results"][0]
        w = (await c.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": g["latitude"], "longitude": g["longitude"], "timezone": "auto",
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,precipitation",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset",
            "forecast_days": max(1, min(int(days), 7))})).json()
    cur = w.get("current", {})
    d = w.get("daily", {})
    forecast = [
        {"datum": d["time"][i], "wetter": _WMO.get(d["weather_code"][i], "?"),
         "min": d["temperature_2m_min"][i], "max": d["temperature_2m_max"][i],
         "regen_%": d["precipitation_probability_max"][i]}
        for i in range(len(d.get("time", [])))
    ]
    return {
        "ort": f"{g['name']}, {g.get('country', '')}",
        "jetzt": {"temp": cur.get("temperature_2m"), "gefühlt": cur.get("apparent_temperature"),
                  "wetter": _WMO.get(cur.get("weather_code"), "?"), "wind_kmh": cur.get("wind_speed_10m"),
                  "feuchte_%": cur.get("relative_humidity_2m"), "niederschlag_mm": cur.get("precipitation")},
        "vorhersage": forecast,
    }
